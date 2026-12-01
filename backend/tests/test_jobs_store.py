import concurrent.futures
import sqlite3
import stat
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from test_storage import record

from codetrace_backend.errors import ServiceError
from codetrace_backend.jobs_store import JobStore
from codetrace_backend.storage import MIGRATIONS, Database


class JobStoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.database = Database(self.root / "state" / "codetrace.sqlite3")
        self.database.initialise()
        self.repository = self.database.register(record(), False)
        self.store = JobStore(self.database)

    def create(self, key=None, request_hash="request", retry_of=None):
        return self.store.create(
            {"repository_id": self.repository["id"], "scope": "unstaged", "paths": []},
            {"snapshot_hash": "a" * 64, "base_ref": None},
            self.repository,
            key,
            request_hash,
            retry_of,
        )

    def test_idempotency_same_body_replays_and_different_body_conflicts(self):
        job = self.create("same-key")
        self.assertEqual(self.create("same-key")["id"], job["id"])
        with self.assertRaises(ServiceError) as caught:
            self.create("same-key", "different")
        self.assertEqual(caught.exception.code, "IDEMPOTENCY_CONFLICT")

    def test_concurrent_idempotency_and_claim_allow_one_job_and_one_worker(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            jobs = list(pool.map(lambda _: self.create("parallel-key"), range(4)))
        self.assertEqual(len({job["id"] for job in jobs}), 1)
        self.create()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            claimed = list(pool.map(lambda _: self.store.claim(), range(4)))
        self.assertEqual(sum(job is not None for job in claimed), 1)

    def test_pending_and_storage_caps_do_not_overwrite_history(self):
        job = self.create()
        for name, expected in (("MAX_PENDING", "QUEUE_FULL"), ("MAX_JOBS", "JOB_LIMIT")):
            with (
                patch(f"codetrace_backend.jobs_store.{name}", 1),
                self.assertRaises(ServiceError) as caught,
            ):
                self.create()
            self.assertEqual(caught.exception.code, expected)
        self.assertEqual(self.store.get(job["id"])["status"], "queued")

    def test_queued_cancel_terminal_cancel_and_running_cancel_win_over_completion(self):
        queued = self.create()
        self.assertEqual(self.store.cancel(queued["id"])["status"], "cancelled")
        running = self.create()
        self.store.claim()
        self.assertEqual(self.store.cancel(running["id"])["status"], "running")
        self.store.finish(
            running["id"], "completed", result={"summary": "must not persist", "findings": []}
        )
        result = self.store.get(running["id"])
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(result["result"])
        self.assertEqual(self.store.cancel(running["id"])["status"], "cancelled")

    def test_restart_interrupts_running_but_preserves_queued_work(self):
        running = self.create()
        self.store.claim()
        queued = self.create()
        self.store.recover()
        self.assertEqual(self.store.get(running["id"])["status"], "interrupted")
        self.assertEqual(self.store.get(running["id"])["error_code"], "SERVICE_RESTARTED")
        self.assertEqual(self.store.claim()["id"], queued["id"])

    def test_restart_honors_a_persisted_running_cancellation(self):
        job = self.create()
        self.store.claim()
        self.store.cancel(job["id"])
        self.store.recover()
        restored = self.store.get(job["id"])
        self.assertEqual(restored["status"], "cancelled")
        self.assertIsNone(restored["result"])

    def test_retry_links_parent_and_completed_jobs_are_not_retryable(self):
        parent = self.create()
        self.store.claim()
        self.store.finish(parent["id"], "completed", result={"summary": "done", "findings": []})
        with self.assertRaises(ServiceError):
            self.create(retry_of=parent["id"])
        self.store.cancel(parent["id"])
        retryable = self.create()
        self.store.cancel(retryable["id"])
        self.assertEqual(self.create(retry_of=retryable["id"])["retry_of"], retryable["id"])

    def test_registration_removal_cascades_jobs_and_late_finish_cannot_resurrect(self):
        job = self.create()
        self.store.claim()
        self.database.delete(self.repository["id"])
        self.store.finish(job["id"], "completed", result={"summary": "gone", "findings": []})
        with self.assertRaises(ServiceError):
            self.store.get(job["id"])
        self.assertEqual(self.store.list(10, 0, None, None)["total"], 0)

    def test_v1_upgrade_preserves_registrations_and_creates_private_backup(self):
        legacy = Database(self.root / "legacy" / "codetrace.sqlite3")
        with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:1]):
            legacy.initialise()
            saved = legacy.register(record(), True)
        legacy.initialise()
        self.assertEqual(legacy.status()["schema_version"], 6)
        self.assertEqual(legacy.active()["id"], saved["id"])
        backup = next(legacy.path.parent.glob("*.bak"))
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        with closing(sqlite3.connect(backup)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
