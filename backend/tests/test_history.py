import asyncio
import concurrent.futures
import sqlite3
import stat
import tempfile
import time
import unittest
from contextlib import closing
from functools import partial
from pathlib import Path
from unittest.mock import patch

import test_reviews
from test_storage import record

from codetrace_backend.history import HistoryStore
from codetrace_backend.jobs_store import JobStore
from codetrace_backend.schemas import RetentionSettings
from codetrace_backend.storage import MIGRATIONS, Database


class HistoryApiTests(unittest.TestCase):
    setUp = test_reviews.ReviewApiTests.setUp
    submit = test_reviews.ReviewApiTests.submit
    process = test_reviews.ReviewApiTests.process
    get = test_reviews.ReviewApiTests.get

    def completed(self):
        job = self.submit()
        self.process()
        return self.get(job["id"])

    def test_feedback_membership_upsert_and_immutable_result(self):
        job = self.completed()
        finding = job["result"]["findings"][0]
        endpoint = f"/api/v1/jobs/{job['id']}/findings/{finding['id']}/feedback"
        for rating in ("useful", "not_useful", "unresolved"):
            response = self.client.put(endpoint, json={"rating": rating})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["rating"], rating)
        feedback = self.client.get(f"/api/v1/jobs/{job['id']}/feedback").json()
        self.assertEqual(len(feedback["items"]), 1)
        self.assertEqual(self.get(job["id"]), job)
        other = self.completed()
        self.assertEqual(
            self.client.put(
                endpoint.replace(job["id"], other["id"]), json={"rating": "useful"}
            ).status_code,
            404,
        )
        for payload in ({"rating": "approved"}, {"rating": "useful", "comment": "source"}):
            self.assertEqual(self.client.put(endpoint, json=payload).status_code, 422)
        self.assertEqual(
            HistoryStore(self.worker.store.database).feedback(job["id"])["items"][0]["rating"],
            feedback["items"][0]["rating"],
        )

    def test_scope_date_filters_pagination_and_validation(self):
        first = self.completed()
        self.submit(scope="staged")
        query = {
            "scope": "unstaged",
            "status": "completed",
            "created_from": first["created_at"],
            "limit": 1,
        }
        response = self.client.get("/api/v1/jobs", params=query).json()
        self.assertEqual(response["total"], 1)
        self.assertEqual(response["items"][0]["id"], first["id"])
        self.assertEqual(
            self.client.get("/api/v1/jobs", params={**query, "offset": 1}).json()["items"], []
        )
        self.assertEqual(
            self.client.get("/api/v1/jobs", params={"created_before": first["created_at"]}).json()[
                "total"
            ],
            0,
        )
        for params in (
            {"created_from": "2026-01-01T00:00:00"},
            {"scope": "both"},
            {"created_from": first["created_at"], "created_before": first["created_at"]},
        ):
            self.assertEqual(self.client.get("/api/v1/jobs", params=params).status_code, 422)

    def test_delete_cascades_feedback_keeps_pending_and_registrations(self):
        job = self.completed()
        finding = job["result"]["findings"][0]
        self.client.put(
            f"/api/v1/jobs/{job['id']}/findings/{finding['id']}/feedback", json={"rating": "useful"}
        )
        queued = self.submit()
        self.assertEqual(self.client.delete(f"/api/v1/jobs/{queued['id']}").status_code, 409)
        self.assertEqual(
            self.client.delete(
                "/api/v1/jobs", params={"repository_id": self.repository["id"]}
            ).json(),
            {"deleted_jobs": 1, "pending_jobs": 1},
        )
        self.assertEqual(self.client.get(f"/api/v1/jobs/{job['id']}").status_code, 404)
        with self.worker.store.database.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM finding_feedback").fetchone()[0], 0
            )
            self.assertEqual(connection.execute("SELECT count(*) FROM findings").fetchone()[0], 0)
        self.assertTrue((self.repo / "sample.py").exists())
        self.assertEqual(self.client.get("/api/v1/repositories").json()["total"], 1)
        self.client.post(f"/api/v1/jobs/{queued['id']}/cancel")
        self.assertEqual(
            self.client.delete(f"/api/v1/jobs/{queued['id']}").json()["deleted_jobs"], 1
        )

    def test_new_writes_require_csrf_and_authentication(self):
        job = self.completed()
        finding = job["result"]["findings"][0]
        self.client.headers.pop("Authorization")
        self.client.post(
            "/api/v1/session",
            headers={"Origin": self.settings.origin},
            json={"token": test_reviews.TOKEN},
        )
        for method, endpoint, payload in [
            ("DELETE", "/api/v1/jobs", None),
            ("DELETE", f"/api/v1/jobs/{job['id']}", None),
            ("PUT", "/api/v1/history/retention", {"max_age_days": 1, "max_terminal_jobs": 1}),
            ("POST", "/api/v1/history/prune", None),
            (
                "PUT",
                f"/api/v1/jobs/{job['id']}/findings/{finding['id']}/feedback",
                {"rating": "useful"},
            ),
        ]:
            response = self.client.request(
                method, endpoint, headers={"Origin": self.settings.origin}, json=payload
            )
            self.assertEqual(response.status_code, 403)
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/v1/history/retention").status_code, 401)

    def test_retention_opt_in_bounds_and_pending_protection(self):
        policy = "/api/v1/history/retention"
        self.assertEqual(
            self.client.get(policy).json(), {"max_age_days": None, "max_terminal_jobs": None}
        )
        old = self.completed()
        newest = self.completed()
        queued = self.submit()
        for payload in (
            {"max_age_days": 0, "max_terminal_jobs": None},
            {"max_age_days": None, "max_terminal_jobs": 1001},
            {"max_age_days": True, "max_terminal_jobs": None},
        ):
            self.assertEqual(self.client.put(policy, json=payload).status_code, 422)
        self.assertEqual(
            self.client.put(
                policy, json={"max_age_days": None, "max_terminal_jobs": 1}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/api/v1/history/prune").json(), {"deleted_jobs": 1, "pending_jobs": 1}
        )
        self.assertEqual(self.client.get(f"/api/v1/jobs/{old['id']}").status_code, 404)
        self.assertEqual(self.get(newest["id"])["status"], "completed")
        self.assertEqual(self.get(queued["id"])["status"], "queued")
        with self.worker.store.database.connection() as connection:
            connection.execute(
                "UPDATE jobs SET finished_at='2000-01-01T00:00:00+00:00' WHERE id=?",
                (newest["id"],),
            )
        self.client.put(policy, json={"max_age_days": 1, "max_terminal_jobs": None})
        self.assertEqual(self.client.post("/api/v1/history/prune").json()["deleted_jobs"], 1)

    def test_worker_periodically_prunes_after_policy_is_enabled(self):
        job = self.completed()
        with patch("codetrace_backend.reviews.MAINTENANCE_INTERVAL", 0.01):
            self.client.portal.call(partial(self.worker.start, enabled=True))
            with self.worker.store.database.connection() as connection:
                connection.execute(
                    "UPDATE jobs SET finished_at='2000-01-01T00:00:00+00:00' WHERE id=?",
                    (job["id"],),
                )
            self.client.put(
                "/api/v1/history/retention", json={"max_age_days": 1, "max_terminal_jobs": None}
            )
            deadline = time.monotonic() + 2
            while (
                self.client.get(f"/api/v1/jobs/{job['id']}").status_code == 200
                and time.monotonic() < deadline
            ):
                time.sleep(0.01)
            self.assertEqual(self.client.get(f"/api/v1/jobs/{job['id']}").status_code, 404)

    def test_delete_and_feedback_race_cannot_recreate_history(self):
        job = self.completed()
        finding = job["result"]["findings"][0]
        store = HistoryStore(self.worker.store.database)

        def rate():
            from codetrace_backend.errors import ServiceError

            try:
                store.set_feedback(job["id"], finding["id"], "useful")
            except ServiceError as error:
                self.assertEqual(error.code, "JOB_NOT_FOUND")

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(rate), pool.submit(store.delete, job["id"])]
            for future in futures:
                future.result()
        with self.worker.store.database.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM finding_feedback").fetchone()[0], 0
            )

    def test_running_protection_retry_detachment_and_key_expiry(self):
        payload = {"repository_id": self.repository["id"]}
        parent = self.client.post(
            "/api/v1/reviews", json=payload, headers={"Idempotency-Key": "deleteable-key"}
        ).json()
        self.client.post(f"/api/v1/jobs/{parent['id']}/cancel")
        child = self.client.post(f"/api/v1/jobs/{parent['id']}/retry").json()
        self.assertEqual(self.client.delete(f"/api/v1/jobs/{parent['id']}").status_code, 200)
        self.assertIsNone(self.get(child["id"])["retry_of"])
        replay = self.client.post(
            "/api/v1/reviews", json=payload, headers={"Idempotency-Key": "deleteable-key"}
        ).json()
        self.assertNotEqual(replay["id"], parent["id"])
        self.client.post(f"/api/v1/jobs/{replay['id']}/cancel")
        self.client.delete(f"/api/v1/jobs/{replay['id']}")
        self.worker.store.claim()
        self.assertEqual(self.client.delete(f"/api/v1/jobs/{child['id']}").status_code, 409)
        self.assertEqual(self.client.delete("/api/v1/jobs").json()["pending_jobs"], 1)
        self.worker.store.recover()
        self.assertEqual(self.client.delete("/api/v1/jobs").json()["deleted_jobs"], 1)


class HistoryStorageTests(unittest.TestCase):
    def test_schema_two_upgrade_preserves_jobs_backup_and_policy_and_feedback_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / "state/data.sqlite3")
            with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:2]):
                db.initialise()
                repo = db.register(record(), True)
                store = JobStore(db)
                job = {"id": "11111111-1111-4111-8111-111111111111"}
                with db.connection() as connection:
                    connection.execute(
                        """INSERT INTO jobs (id, repository_id, kind, status, scope, paths_json,
                        snapshot_hash, limits_json, exclusions_json, request_hash, created_at, result_json)
                        VALUES (?, ?, 'review', 'completed', 'unstaged', '[]', ?, '{}', '[]', 'request', ?, ?)""",
                        (
                            job["id"],
                            repo["id"],
                            "a" * 64,
                            "2026-11-29T00:00:00+00:00",
                            '{"summary":"fixture"}',
                        ),
                    )
                    connection.execute(
                        "INSERT INTO findings VALUES ('finding', ?, 'hash', ?)",
                        (job["id"], '{"id":"finding","fingerprint":"hash"}'),
                    )
            original = store.get(job["id"])
            db.initialise()
            self.assertEqual(store.get(job["id"]), original)
            backup = next(db.path.parent.glob("*.bak"))
            self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
            with closing(sqlite3.connect(backup)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
            history = HistoryStore(db)
            history.set_feedback(job["id"], "finding", "useful")
            history.set_retention(RetentionSettings(max_age_days=30, max_terminal_jobs=100))
            db.initialise()
            self.assertEqual(history.feedback(job["id"])["items"][0]["rating"], "useful")
            self.assertEqual(history.retention()["max_age_days"], 30)
            with db.connection() as connection:
                connection.execute(
                    "UPDATE jobs SET finished_at='2000-01-01T00:00:00+00:00' WHERE id=?",
                    (job["id"],),
                )
            from codetrace_backend.repositories import RepositoryService
            from codetrace_backend.reviews import ReviewWorker

            asyncio.run(ReviewWorker(store, RepositoryService(db)).start(enabled=False))
            self.assertEqual(store.list(1, 0, None, None)["total"], 0)
