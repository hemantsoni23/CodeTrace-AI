import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .errors import ServiceError
from .files import ensure_private_directory, open_private

APPLICATION_ID = 0x43545243
MAX_REPOSITORIES = 100


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Migration:
    version: int
    statements: tuple[str, ...]


MIGRATIONS = (
    Migration(
        1,
        (
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)",
            """CREATE TABLE repositories (
            id TEXT PRIMARY KEY, root TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
            root_device INTEGER NOT NULL, root_inode INTEGER NOT NULL,
            git_dir TEXT NOT NULL, git_device INTEGER NOT NULL, git_inode INTEGER NOT NULL,
            exclusions_json TEXT NOT NULL, limits_json TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )""",
            """CREATE TABLE application_state (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            active_repository_id TEXT REFERENCES repositories(id) ON DELETE SET NULL
        )""",
            "INSERT INTO application_state VALUES (1, NULL)",
            "CREATE INDEX repositories_created ON repositories(created_at, id)",
        ),
    ),
    Migration(
        2,
        (
            """CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                repository_id TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
                kind TEXT NOT NULL CHECK(kind='review'),
                status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed','cancelled','interrupted')),
                stage TEXT CHECK(stage IN ('collecting_context','running_checks','validating')),
                scope TEXT NOT NULL CHECK(scope IN ('staged','unstaged','untracked')),
                paths_json TEXT NOT NULL, snapshot_hash TEXT NOT NULL, base_ref TEXT,
                limits_json TEXT NOT NULL, exclusions_json TEXT NOT NULL,
                request_hash TEXT NOT NULL, idempotency_hash TEXT UNIQUE,
                retry_of TEXT REFERENCES jobs(id) ON DELETE SET NULL,
                cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0,1)),
                created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
                error_code TEXT, error_message TEXT, result_json TEXT
            )""",
            "CREATE INDEX jobs_queue ON jobs(status, created_at, id)",
            "CREATE INDEX jobs_repository ON jobs(repository_id, created_at, id)",
            """CREATE TABLE findings (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                fingerprint TEXT NOT NULL, payload_json TEXT NOT NULL,
                UNIQUE(job_id, fingerprint)
            )""",
            "CREATE INDEX findings_job ON findings(job_id)",
        ),
    ),
    Migration(
        3,
        (
            """CREATE TABLE finding_feedback (
                finding_id TEXT PRIMARY KEY REFERENCES findings(id) ON DELETE CASCADE,
                rating TEXT NOT NULL CHECK(rating IN ('useful','not_useful','unresolved')),
                updated_at TEXT NOT NULL
            )""",
            """CREATE TABLE history_retention (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                max_age_days INTEGER CHECK(max_age_days BETWEEN 1 AND 3650),
                max_terminal_jobs INTEGER CHECK(max_terminal_jobs BETWEEN 1 AND 1000)
            )""",
            "INSERT INTO history_retention VALUES (1, NULL, NULL)",
        ),
    ),
    Migration(
        4,
        (
            "ALTER TABLE jobs ADD COLUMN provider TEXT NOT NULL DEFAULT 'deterministic' CHECK(provider IN ('deterministic','local_model'))",
            "ALTER TABLE jobs ADD COLUMN provider_options_json TEXT",
            "ALTER TABLE jobs ADD COLUMN provider_stage TEXT CHECK(provider_stage='waiting_for_model')",
        ),
    ),
    Migration(
        5,
        (
            """CREATE TABLE index_jobs (
                id TEXT PRIMARY KEY, repository_id TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
                status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed','cancelled','interrupted')),
                stage TEXT CHECK(stage IN ('scanning','parsing','validating')),
                options_json TEXT NOT NULL, exclusions_json TEXT NOT NULL,
                request_hash TEXT NOT NULL, idempotency_hash TEXT UNIQUE,
                processed_files INTEGER NOT NULL DEFAULT 0, total_files INTEGER NOT NULL DEFAULT 0,
                cancel_requested INTEGER NOT NULL DEFAULT 0,
                retry_of TEXT REFERENCES index_jobs(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
                error_code TEXT, error_message TEXT, result_json TEXT
            )""",
            "CREATE INDEX index_jobs_queue ON index_jobs(status, created_at, id)",
            "CREATE INDEX index_jobs_repository ON index_jobs(repository_id, created_at, id)",
            """CREATE TABLE repository_indexes (
                repository_id TEXT PRIMARY KEY REFERENCES repositories(id) ON DELETE CASCADE,
                generation_id TEXT NOT NULL, indexed_at TEXT NOT NULL, result_json TEXT NOT NULL
            )""",
            """CREATE TABLE indexed_files (
                repository_id TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
                path TEXT NOT NULL, content_hash TEXT, extractor_version TEXT NOT NULL,
                summary_json TEXT NOT NULL, imports_json TEXT NOT NULL, references_json TEXT NOT NULL,
                PRIMARY KEY(repository_id, path)
            )""",
            """CREATE TABLE indexed_symbols (
                repository_id TEXT NOT NULL, path TEXT NOT NULL, ordinal INTEGER NOT NULL,
                name TEXT NOT NULL, qualified_name TEXT NOT NULL, payload_json TEXT NOT NULL,
                PRIMARY KEY(repository_id, path, ordinal),
                FOREIGN KEY(repository_id, path) REFERENCES indexed_files(repository_id, path) ON DELETE CASCADE
            )""",
            "CREATE INDEX indexed_symbols_name ON indexed_symbols(repository_id, name, path)",
        ),
    ),
    Migration(
        6,
        (
            "ALTER TABLE jobs ADD COLUMN context_options_json TEXT",
            """CREATE TABLE indexed_terms (
                repository_id TEXT NOT NULL, path TEXT NOT NULL, term TEXT NOT NULL,
                frequency INTEGER NOT NULL CHECK(frequency BETWEEN 1 AND 100000),
                PRIMARY KEY(repository_id, path, term),
                FOREIGN KEY(repository_id, path) REFERENCES indexed_files(repository_id, path) ON DELETE CASCADE
            )""",
            "CREATE INDEX indexed_terms_lookup ON indexed_terms(repository_id, term, path)",
        ),
    ),
    Migration(
        7,
        (
            """CREATE TABLE provenance_labels (
                id TEXT PRIMARY KEY, repository_id TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
                snapshot_hash TEXT NOT NULL, target_key TEXT NOT NULL UNIQUE, payload_json TEXT NOT NULL
            )""",
            "CREATE INDEX provenance_labels_snapshot ON provenance_labels(repository_id,snapshot_hash)",
            """CREATE TABLE provenance_events (
                id TEXT PRIMARY KEY, repository_id TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
                snapshot_hash TEXT NOT NULL, payload_json TEXT NOT NULL
            )""",
            "CREATE INDEX provenance_events_snapshot ON provenance_events(repository_id,snapshot_hash)",
        ),
    ),
    Migration(
        8,
        (
            """CREATE TABLE evaluation_datasets (
                sha256 TEXT PRIMARY KEY, id TEXT NOT NULL, version INTEGER NOT NULL,
                manifest_json TEXT NOT NULL, created_at TEXT NOT NULL
            )""",
            """CREATE TABLE evaluation_jobs (
                id TEXT PRIMARY KEY,
                dataset_sha256 TEXT NOT NULL REFERENCES evaluation_datasets(sha256),
                status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed','cancelled','interrupted')),
                stage TEXT CHECK(stage='evaluating'),
                split TEXT NOT NULL CHECK(split IN ('development','held_out','all')),
                options_json TEXT NOT NULL, backend_version TEXT NOT NULL, matching_policy TEXT NOT NULL,
                processed_cases INTEGER NOT NULL DEFAULT 0 CHECK(processed_cases>=0),
                total_cases INTEGER NOT NULL CHECK(total_cases BETWEEN 1 AND 100),
                request_hash TEXT NOT NULL, idempotency_hash TEXT UNIQUE,
                retry_of TEXT REFERENCES evaluation_jobs(id) ON DELETE SET NULL,
                cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0,1)),
                created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
                error_code TEXT, error_message TEXT, result_json TEXT
            )""",
            "CREATE INDEX evaluation_jobs_queue ON evaluation_jobs(status,created_at,id)",
            "CREATE INDEX evaluation_jobs_dataset ON evaluation_jobs(dataset_sha256,created_at,id)",
        ),
    ),
    Migration(
        9,
        (
            """CREATE TABLE evaluation_judgments (
                evaluation_id TEXT NOT NULL REFERENCES evaluation_jobs(id) ON DELETE CASCADE,
                case_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=1),
                decisions_json TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY(evaluation_id,case_id)
            )""",
        ),
    ),
)


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connection(self, *, create: bool = False):
        if create:
            ensure_private_directory(self.path.parent)
        elif not self.path.exists():
            raise ServiceError(
                "DATABASE_UNAVAILABLE", "The local database is not initialised.", 503
            )
        descriptor = open_private(self.path, os.O_RDWR | (os.O_CREAT if create else 0))
        os.close(descriptor)
        connection = None
        try:
            connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA secure_delete = ON")
            yield connection
        except sqlite3.Error as exc:
            raise ServiceError(
                "DATABASE_ERROR",
                "The local database could not be read or updated. Preserve it before recovery.",
                503,
            ) from exc
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def check_identity(connection: sqlite3.Connection) -> tuple[int, int]:
        application = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        if application != APPLICATION_ID and (application != 0 or version != 0 or tables):
            raise ServiceError(
                "DATABASE_IDENTITY_ERROR",
                "This database is not a recognised CodeTrace database.",
                503,
            )
        if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ServiceError(
                "DATABASE_CORRUPT",
                "Database integrity checks failed. No replacement was created.",
                503,
            )
        return application, version

    def backup_connection(self, connection: sqlite3.Connection, version: int) -> Path:
        destination = self.path.with_name(f"{self.path.name}.v{version}.{uuid4().hex[:12]}.bak")
        descriptor = open_private(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        os.close(descriptor)
        backup = sqlite3.connect(destination)
        try:
            connection.backup(backup)
        except BaseException:
            backup.close()
            destination.unlink(missing_ok=True)
            raise
        else:
            backup.close()
        return destination

    def initialise(self) -> None:
        with self.connection(create=True) as connection:
            _, version = self.check_identity(connection)
            if version > MIGRATIONS[-1].version:
                raise ServiceError(
                    "DATABASE_VERSION_UNSUPPORTED",
                    "This database needs a newer CodeTrace version. It was not downgraded.",
                    503,
                )
            if version and version < MIGRATIONS[-1].version:
                self.backup_connection(connection, version)
            connection.execute("BEGIN IMMEDIATE")
            try:
                for migration in MIGRATIONS:
                    if migration.version <= version:
                        continue
                    for statement in migration.statements:
                        connection.execute(statement)
                    connection.execute(
                        "INSERT INTO schema_migrations VALUES (?, ?)", (migration.version, now())
                    )
                    connection.execute(f"PRAGMA user_version = {migration.version}")
                connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                versions = [
                    row[0]
                    for row in connection.execute(
                        "SELECT version FROM schema_migrations ORDER BY version"
                    )
                ]
                if versions != [migration.version for migration in MIGRATIONS]:
                    raise ServiceError(
                        "DATABASE_SCHEMA_ERROR",
                        "Database migration records do not match this service.",
                        503,
                    )
                state = connection.execute(
                    "SELECT active_repository_id FROM application_state WHERE singleton=1"
                ).fetchone()
                if state is None:
                    raise ServiceError(
                        "DATABASE_SCHEMA_ERROR", "The application state row is missing.", 503
                    )
                connection.execute(
                    """SELECT id, root, name, root_device, root_inode, git_dir, git_device,
                        git_inode, exclusions_json, limits_json, created_at, updated_at
                        FROM repositories LIMIT 1"""
                ).fetchone()
                if MIGRATIONS[-1].version >= 2:
                    connection.execute(
                        "SELECT id, status, stage, result_json FROM jobs LIMIT 1"
                    ).fetchone()
                    connection.execute("SELECT id, payload_json FROM findings LIMIT 1").fetchone()
                if MIGRATIONS[-1].version >= 3:
                    connection.execute(
                        "SELECT finding_id, rating, updated_at FROM finding_feedback LIMIT 1"
                    ).fetchone()
                    if (
                        connection.execute(
                            "SELECT max_age_days, max_terminal_jobs FROM history_retention WHERE singleton=1"
                        ).fetchone()
                        is None
                    ):
                        raise ServiceError(
                            "DATABASE_SCHEMA_ERROR", "History retention settings are missing.", 503
                        )
                if MIGRATIONS[-1].version >= 4:
                    connection.execute(
                        "SELECT provider, provider_options_json, provider_stage FROM jobs LIMIT 1"
                    ).fetchone()
                if MIGRATIONS[-1].version >= 5:
                    for query in (
                        "SELECT status, options_json, result_json FROM index_jobs LIMIT 1",
                        "SELECT generation_id, result_json FROM repository_indexes LIMIT 1",
                        "SELECT content_hash, summary_json FROM indexed_files LIMIT 1",
                        "SELECT name, qualified_name, payload_json FROM indexed_symbols LIMIT 1",
                    ):
                        connection.execute(query).fetchone()
                if MIGRATIONS[-1].version >= 6:
                    connection.execute("SELECT context_options_json FROM jobs LIMIT 1").fetchone()
                    connection.execute(
                        "SELECT term, frequency FROM indexed_terms LIMIT 1"
                    ).fetchone()
                if MIGRATIONS[-1].version >= 7:
                    connection.execute(
                        "SELECT target_key,payload_json FROM provenance_labels LIMIT 1"
                    ).fetchone()
                    connection.execute(
                        "SELECT snapshot_hash,payload_json FROM provenance_events LIMIT 1"
                    ).fetchone()
                if MIGRATIONS[-1].version >= 8:
                    connection.execute(
                        "SELECT sha256,manifest_json FROM evaluation_datasets LIMIT 1"
                    ).fetchone()
                    connection.execute(
                        "SELECT status,options_json,result_json FROM evaluation_jobs LIMIT 1"
                    ).fetchone()
                if MIGRATIONS[-1].version >= 9:
                    connection.execute(
                        "SELECT revision,decisions_json FROM evaluation_judgments LIMIT 1"
                    ).fetchone()
                if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise ServiceError(
                        "DATABASE_SCHEMA_ERROR", "Database relationships failed validation.", 503
                    )
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def backup(self) -> Path:
        with self.connection() as connection:
            application, version = self.check_identity(connection)
            if application != APPLICATION_ID or version == 0:
                raise ServiceError(
                    "DATABASE_IDENTITY_ERROR",
                    "Only initialised CodeTrace databases can be backed up.",
                    503,
                )
            return self.backup_connection(connection, version)

    def status(self) -> dict:
        with self.connection() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            total = connection.execute("SELECT count(*) FROM repositories").fetchone()[0]
        return {"schema_version": version, "registered_repositories": total}

    @staticmethod
    def record(row: sqlite3.Row) -> dict:
        value = dict(row)
        value["exclusions"] = json.loads(value.pop("exclusions_json"))
        value["limits"] = json.loads(value.pop("limits_json"))
        value["is_active"] = bool(value.pop("is_active", False))
        return value

    def get(self, repository_id: str) -> dict:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT r.*, r.id=s.active_repository_id AS is_active
                FROM repositories r CROSS JOIN application_state s WHERE r.id=?
            """,
                (repository_id,),
            ).fetchone()
            if row is None:
                raise ServiceError(
                    "REPOSITORY_NOT_FOUND", "Repository registration not found.", 404
                )
            return self.record(row)

    def list(self, limit: int, offset: int) -> dict:
        with self.connection() as connection:
            connection.execute("BEGIN")
            total = connection.execute("SELECT count(*) FROM repositories").fetchone()[0]
            rows = connection.execute(
                """
                SELECT r.*, r.id=s.active_repository_id AS is_active
                FROM repositories r CROSS JOIN application_state s
                ORDER BY r.created_at, r.id LIMIT ? OFFSET ?
            """,
                (limit, offset),
            ).fetchall()
        return {
            "items": [self.record(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def register(self, value: dict, make_active: bool) -> dict:
        identifier = str(uuid4())
        stamp = now()
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM repositories WHERE root=?", (value["root"],)
            ).fetchone():
                raise ServiceError(
                    "REPOSITORY_ALREADY_REGISTERED",
                    "This canonical root is already registered.",
                    409,
                )
            if (
                connection.execute("SELECT count(*) FROM repositories").fetchone()[0]
                >= MAX_REPOSITORIES
            ):
                raise ServiceError(
                    "REPOSITORY_LIMIT", "At most 100 repositories can be registered.", 409
                )
            connection.execute(
                """INSERT INTO repositories VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    identifier,
                    value["root"],
                    value["name"],
                    value["root_device"],
                    value["root_inode"],
                    value["git_dir"],
                    value["git_device"],
                    value["git_inode"],
                    json.dumps(value["exclusions"]),
                    json.dumps(value["limits"]),
                    stamp,
                    stamp,
                ),
            )
            current = connection.execute(
                "SELECT active_repository_id FROM application_state WHERE singleton=1"
            ).fetchone()[0]
            if make_active or current is None:
                connection.execute(
                    "UPDATE application_state SET active_repository_id=? WHERE singleton=1",
                    (identifier,),
                )
            connection.commit()
        return self.get(identifier)

    def active(self) -> dict | None:
        with self.connection() as connection:
            row = connection.execute("""
                SELECT r.*, 1 AS is_active FROM repositories r
                JOIN application_state s ON r.id=s.active_repository_id WHERE s.singleton=1
            """).fetchone()
        return self.record(row) if row else None

    def set_active(self, identifier: str | None) -> dict | None:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if (
                identifier is not None
                and connection.execute(
                    "SELECT 1 FROM repositories WHERE id=?", (identifier,)
                ).fetchone()
                is None
            ):
                raise ServiceError(
                    "REPOSITORY_NOT_FOUND", "Repository registration not found.", 404
                )
            connection.execute(
                "UPDATE application_state SET active_repository_id=? WHERE singleton=1",
                (identifier,),
            )
            connection.commit()
        return self.get(identifier) if identifier else None

    def delete(self, identifier: str) -> None:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute("DELETE FROM repositories WHERE id=?", (identifier,))
            if cursor.rowcount == 0:
                raise ServiceError(
                    "REPOSITORY_NOT_FOUND", "Repository registration not found.", 404
                )
            connection.commit()
