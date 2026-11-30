import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from repo_fixtures import git, make_repository

from codetrace_backend.app import create_app
from codetrace_backend.config import Settings
from codetrace_backend.review_rules import analyze

TOKEN = "r" * 43
SOURCE = "def load():\n    try:\n        return 1\n    except:\n        pass\n"


class ReviewApiTests(unittest.TestCase):
    def test_submission_precondition_and_duplicate_idempotency_headers_are_rejected(self):
        payload = {"repository_id": self.repository["id"], "snapshot_hash": "0" * 64}
        response = self.client.post("/api/v1/reviews", json=payload)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.client.get("/api/v1/jobs").json()["total"], 0)
        response = self.client.post(
            "/api/v1/reviews",
            json={"repository_id": self.repository["id"]},
            headers=[
                ("Idempotency-Key", "first-valid-key"),
                ("Idempotency-Key", "other-valid-key"),
            ],
        )
        self.assertEqual(response.status_code, 400)

    def test_shutdown_signals_interrupt_active_work_and_keeps_queued_jobs(self):
        job = self.submit()
        queued = self.submit(scope="staged")
        started, release = threading.Event(), threading.Event()

        def slow(snapshot, cancel):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Test did not release worker")
            return analyze(snapshot, cancel)

        with patch("codetrace_backend.providers.analyze", side_effect=slow):
            future = self.client.portal.start_task_soon(self.worker.process_one)
            try:
                self.assertTrue(started.wait(2))
                self.client.portal.call(self.worker.close)
                self.assertEqual(
                    self.client.post(
                        "/api/v1/reviews", json={"repository_id": self.repository["id"]}
                    ).status_code,
                    503,
                )
            finally:
                release.set()
                future.result(3)
        self.assertEqual(self.get(job["id"])["status"], "interrupted")
        self.assertEqual(self.get(queued["id"])["status"], "queued")

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = make_repository(self.root / "repo")
        (self.repo / "sample.py").write_text(SOURCE)
        self.settings = Settings(self.root / "state")
        self.app = create_app(self.settings, TOKEN, start_review_worker=False)
        self.client = self.enterContext(TestClient(self.app, base_url=self.settings.origin))
        self.client.headers["Authorization"] = f"Bearer {TOKEN}"
        self.repository = self.client.post(
            "/api/v1/repositories", json={"root": str(self.repo), "trusted": True}
        ).json()
        self.worker = self.app.state.review_worker

    def submit(self, **kwargs):
        response = self.client.post(
            "/api/v1/reviews", json={"repository_id": self.repository["id"], **kwargs}
        )
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()

    def process(self):
        return self.client.portal.call(self.worker.process_one)

    def get(self, identifier):
        response = self.client.get(f"/api/v1/jobs/{identifier}")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_job_is_persisted_queued_then_completed_with_source_free_validated_findings(self):
        job = self.submit()
        self.assertEqual(job["status"], "queued")
        self.assertIsNone(job["stage"])
        self.assertIsNone(job["result"])
        self.assertTrue(self.process())
        completed = self.get(job["id"])
        self.assertEqual(completed["status"], "completed")
        self.assertIsNone(completed["stage"])
        self.assertEqual(completed["result"]["findings"][0]["line_start"], 4)
        self.assertFalse(completed["result"]["stale_at_completion"])
        self.assertEqual((self.repo / "sample.py").read_text(), SOURCE)
        self.assertEqual(git(self.repo, "show", ":sample.py"), b"value = 1\n")
        self.assertNotIn(SOURCE, json.dumps(completed))
        database = self.settings.database_file.read_bytes()
        self.assertNotIn(SOURCE.encode(), database)
        self.assertNotIn(TOKEN.encode(), database)
        listing = self.client.get("/api/v1/jobs").json()
        self.assertNotIn("result", listing["items"][0])

    def test_unchanged_scope_and_explicit_untracked_selection(self):
        staged = self.submit(scope="staged")
        self.process()
        self.assertEqual(self.get(staged["id"])["result"]["findings"], [])
        (self.repo / "new helper.py").write_text(SOURCE)
        for payload in (
            {"scope": "untracked"},
            {"scope": "unstaged", "paths": ["sample.py"]},
            {"scope": "untracked", "paths": ["../outside.py"]},
        ):
            self.assertEqual(
                self.client.post(
                    "/api/v1/reviews", json={"repository_id": self.repository["id"], **payload}
                ).status_code,
                400,
            )
        job = self.submit(scope="untracked", paths=["new helper.py"])
        self.process()
        self.assertEqual(self.get(job["id"])["result"]["findings"][0]["path"], "new helper.py")

    def test_stale_inputs_fail_without_findings_and_retry_captures_fresh_inputs(self):
        job = self.submit()
        (self.repo / "sample.py").write_text(SOURCE + "value = 3\n")
        self.process()
        failed = self.get(job["id"])
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["error_code"], "SNAPSHOT_CHANGED")
        self.assertIsNone(failed["result"])
        retry = self.client.post(f"/api/v1/jobs/{job['id']}/retry").json()
        self.assertEqual(retry["retry_of"], job["id"])
        self.assertNotEqual(retry["snapshot_hash"], job["snapshot_hash"])
        self.process()
        self.assertEqual(self.get(retry["id"])["status"], "completed")
        self.assertEqual(self.client.post(f"/api/v1/jobs/{retry['id']}/retry").status_code, 409)

    def test_changed_inputs_during_checks_are_marked_stale_at_completion(self):
        job = self.submit()

        def modify(snapshot, cancel):
            result = analyze(snapshot, cancel)
            (self.repo / "sample.py").write_text("value = 0\n")
            return result

        with patch("codetrace_backend.providers.analyze", side_effect=modify):
            self.process()
        result = self.get(job["id"])["result"]
        self.assertTrue(result["stale_at_completion"])
        self.assertEqual(result["findings"][0]["snapshot_hash"], job["snapshot_hash"])

    def test_invalid_python_and_skipped_content_disclose_no_checks(self):
        (self.repo / "sample.py").write_text("def broken(:\n")
        job = self.submit()
        self.process()
        result = self.get(job["id"])["result"]
        self.assertEqual(result["checks_run"], 0)
        self.assertEqual(result["summary"], "No checks ran for this snapshot.")
        self.assertTrue(result["skipped"])

    def test_queued_cancel_and_terminal_cancel_are_idempotent(self):
        job = self.submit()
        for _ in range(2):
            response = self.client.post(f"/api/v1/jobs/{job['id']}/cancel")
            self.assertEqual(response.json()["status"], "cancelled")
        self.assertFalse(self.process())

    def test_running_cancel_is_cooperative_and_no_partial_findings_survive(self):
        job = self.submit()
        started, release = threading.Event(), threading.Event()

        def slow(snapshot, cancel):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Test did not release worker")
            return analyze(snapshot, cancel)

        with patch("codetrace_backend.providers.analyze", side_effect=slow):
            future = self.client.portal.start_task_soon(self.worker.process_one)
            try:
                self.assertTrue(started.wait(2))
                running = self.get(job["id"])
                self.assertEqual(running["stage"], "running_checks")
                cancelled = self.client.post(f"/api/v1/jobs/{job['id']}/cancel").json()
                self.assertEqual(cancelled["status"], "running")
                self.assertTrue(cancelled["cancel_requested"])
                self.assertFalse(self.process(), "a second worker cannot claim while one runs")
            finally:
                release.set()
                future.result(3)
        result = self.get(job["id"])
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(result["result"])

    def test_idempotent_replay_uses_original_snapshot_and_body_conflict_is_rejected(self):
        payload = {"repository_id": self.repository["id"], "scope": "unstaged"}
        headers = {"Idempotency-Key": "repeatable-key"}
        first = self.client.post("/api/v1/reviews", json=payload, headers=headers).json()
        (self.repo / "sample.py").write_text("value = 99\n")
        again = self.client.post("/api/v1/reviews", json=payload, headers=headers).json()
        self.assertEqual(first["id"], again["id"])
        conflict = self.client.post(
            "/api/v1/reviews", json={**payload, "scope": "staged"}, headers=headers
        )
        self.assertEqual(conflict.status_code, 409)

    def test_failures_are_safe_and_fabricated_findings_do_not_persist(self):
        for mode in ("exception", "location"):
            job = self.submit()

            def bad(snapshot, cancel):
                if mode == "exception":
                    raise RuntimeError(TOKEN + SOURCE)
                raw = analyze(snapshot, cancel)
                raw["candidates"][0]["line_end"] = 999
                return raw

            with patch("codetrace_backend.providers.analyze", side_effect=bad):
                self.process()
            response = self.get(job["id"])
            self.assertEqual(response["status"], "failed")
            self.assertIsNone(response["result"])
            self.assertNotIn(TOKEN, json.dumps(response))
            self.assertNotIn(SOURCE, json.dumps(response))

    def test_repository_removal_deletes_reviews_and_findings(self):
        job = self.submit()
        self.process()
        self.assertTrue(self.get(job["id"])["result"]["findings"])
        self.assertEqual(
            self.client.delete(f"/api/v1/repositories/{self.repository['id']}").status_code, 204
        )
        self.assertEqual(self.client.get(f"/api/v1/jobs/{job['id']}").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/jobs").json()["total"], 0)
        self.assertTrue((self.repo / "sample.py").exists())

    def test_filters_pagination_and_invalid_inputs(self):
        first = self.submit()
        self.submit(scope="staged")
        self.client.post(f"/api/v1/jobs/{first['id']}/cancel")
        page = self.client.get("/api/v1/jobs?status=cancelled&limit=1").json()
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["items"][0]["id"], first["id"])
        self.assertEqual(self.client.get("/api/v1/jobs?limit=0").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/jobs?status=invented").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/jobs/not-a-uuid").status_code, 422)
        payload = {"repository_id": self.repository["id"], "provider": "invented"}
        self.assertEqual(self.client.post("/api/v1/reviews", json=payload).status_code, 422)

    def test_cookie_mutations_need_origin_csrf_and_unauthed_job_reads_fail(self):
        job = self.submit()
        self.client.headers.pop("Authorization")
        self.assertEqual(self.client.get(f"/api/v1/jobs/{job['id']}").status_code, 401)
        origin = {"Origin": self.settings.origin}
        session = self.client.post("/api/v1/session", json={"token": TOKEN}, headers=origin).json()
        for endpoint in (
            "/api/v1/reviews",
            f"/api/v1/jobs/{job['id']}/cancel",
            f"/api/v1/jobs/{job['id']}/retry",
        ):
            self.assertEqual(
                self.client.post(
                    endpoint, headers=origin, json={"repository_id": self.repository["id"]}
                ).status_code,
                403,
            )
        response = self.client.post(
            f"/api/v1/jobs/{job['id']}/cancel",
            headers={**origin, "X-CSRF-Token": session["csrf_token"]},
        )
        self.assertEqual(response.json()["status"], "cancelled")
