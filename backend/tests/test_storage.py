import shutil
import sqlite3
import stat
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from codetrace_backend.errors import ServiceError
from codetrace_backend.storage import APPLICATION_ID, MIGRATIONS, Database, Migration


def record():
    return {
        "root": "/tmp/synthetic-repo",
        "name": "Synthetic",
        "root_device": 1,
        "root_inode": 2,
        "git_dir": "/tmp/synthetic-repo/.git",
        "git_device": 1,
        "git_inode": 3,
        "exclusions": [],
        "limits": {"max_files": 20, "max_file_bytes": 524288, "max_context_bytes": 204800},
    }


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(temporary) / "state" / "codetrace.sqlite3"
        self.database = Database(self.path)

    def test_initial_schema_permissions_foreign_keys_and_idempotent_startup(self):
        self.database.initialise()
        self.database.initialise()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(
            self.database.status(), {"schema_version": 2, "registered_repositories": 0}
        )
        with self.database.connection() as connection:
            self.assertEqual(
                connection.execute("PRAGMA application_id").fetchone()[0], APPLICATION_ID
            )
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(
                connection.execute("SELECT count(*) FROM schema_migrations").fetchone()[0],
                len(MIGRATIONS),
            )

    def test_future_schema_is_not_downgraded_or_replaced(self):
        self.database.initialise()
        with self.database.connection() as connection:
            connection.execute("PRAGMA user_version=99")
        original = self.path.read_bytes()
        with self.assertRaises(ServiceError) as caught:
            self.database.initialise()
        self.assertEqual(caught.exception.code, "DATABASE_VERSION_UNSUPPORTED")
        self.assertEqual(self.path.read_bytes(), original)

    def test_corrupt_and_unrecognised_databases_are_preserved(self):
        self.path.parent.mkdir(mode=0o700)
        self.path.write_bytes(b"not a database")
        self.path.chmod(0o600)
        with self.assertRaises(ServiceError):
            self.database.initialise()
        self.assertEqual(self.path.read_bytes(), b"not a database")
        self.path.unlink()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("CREATE TABLE unrelated (value TEXT)")
        self.path.chmod(0o600)
        with self.assertRaises(ServiceError) as caught:
            self.database.initialise()
        self.assertEqual(caught.exception.code, "DATABASE_IDENTITY_ERROR")
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertIsNotNone(
                connection.execute(
                    "SELECT name FROM sqlite_master WHERE name='unrelated'"
                ).fetchone()
            )

    def test_failed_migration_rolls_back_schema_and_version_and_keeps_private_backup(self):
        self.database.initialise()
        saved = self.database.register(record(), False)
        broken = Migration(
            MIGRATIONS[-1].version + 1,
            ("ALTER TABLE repositories ADD COLUMN note TEXT", "THIS IS INVALID SQL"),
        )
        with patch("codetrace_backend.storage.MIGRATIONS", (*MIGRATIONS, broken)):
            with self.assertRaises(ServiceError):
                self.database.initialise()
        with self.database.connection() as connection:
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone()[0], MIGRATIONS[-1].version
            )
            self.assertNotIn(
                "note", [row[1] for row in connection.execute("PRAGMA table_info(repositories)")]
            )
        self.assertEqual(self.database.get(saved["id"])["root"], record()["root"])
        backups = list(self.path.parent.glob("*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(stat.S_IMODE(backups[0].stat().st_mode), 0o600)
        with closing(sqlite3.connect(backups[0])) as connection:
            self.assertEqual(
                connection.execute("SELECT id FROM repositories").fetchone()[0], saved["id"]
            )

    def test_successful_migration_advances_version_once(self):
        self.database.initialise()
        migration = Migration(
            MIGRATIONS[-1].version + 1, ("ALTER TABLE repositories ADD COLUMN note TEXT",)
        )
        with patch("codetrace_backend.storage.MIGRATIONS", (*MIGRATIONS, migration)):
            self.database.initialise()
            self.database.initialise()
            self.assertEqual(self.database.status()["schema_version"], MIGRATIONS[-1].version + 1)
        self.assertEqual(len(list(self.path.parent.glob("*.bak"))), 1)

    def test_explicit_backup_can_restore_metadata_without_repository_files(self):
        self.database.initialise()
        saved = self.database.register(record(), True)
        backup = self.database.backup()
        self.database.delete(saved["id"])
        self.assertIsNone(self.database.active())
        shutil.copyfile(backup, self.path)
        self.path.chmod(0o600)
        self.database.initialise()
        self.assertEqual(self.database.active()["id"], saved["id"])

    def test_missing_application_state_is_not_silently_reinitialised(self):
        self.database.initialise()
        with self.database.connection() as connection:
            connection.execute("DELETE FROM application_state")
        with self.assertRaises(ServiceError) as caught:
            self.database.initialise()
        self.assertEqual(caught.exception.code, "DATABASE_SCHEMA_ERROR")
        with self.database.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM application_state").fetchone()[0], 0
            )

    def test_registry_capacity_duplicate_and_selection_failures_are_transactional(self):
        self.database.initialise()
        saved = self.database.register(record(), False)
        with self.assertRaises(ServiceError) as caught:
            self.database.register(record(), False)
        self.assertEqual(caught.exception.code, "REPOSITORY_ALREADY_REGISTERED")
        with patch("codetrace_backend.storage.MAX_REPOSITORIES", 1):
            with self.assertRaises(ServiceError) as caught:
                self.database.register({**record(), "root": "/tmp/another"}, False)
        self.assertEqual(caught.exception.code, "REPOSITORY_LIMIT")
        with self.assertRaises(ServiceError):
            self.database.set_active("missing")
        self.assertEqual(self.database.active()["id"], saved["id"])
