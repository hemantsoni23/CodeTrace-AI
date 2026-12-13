import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import test_cli
from fastapi.testclient import TestClient
from repo_fixtures import git, make_repository

from codetrace_backend import __version__
from codetrace_backend.app import create_app
from codetrace_backend.config import Settings
from codetrace_backend.errors import ServiceError
from codetrace_backend.evaluation.datasets import load_dataset
from codetrace_backend.evaluation.runner import collect_case
from codetrace_backend.storage import MIGRATIONS, Database

TOKEN = "u" * 43


class EvaluationApiTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.settings = Settings(self.root / "state")
        self.app = create_app(self.settings, TOKEN, start_review_worker=False)
        self.client = self.enterContext(TestClient(self.app, base_url=self.settings.origin))
        self.client.headers["Authorization"] = "Bearer " + TOKEN
        self.worker = self.app.state.review_worker
        self.store = self.worker.evaluation_store

    def submit(self, *, key=None, **options):
        response = self.client.post(
            "/api/v1/evaluations",
            json={"dataset_id": "python-review-v1", **options},
            headers={"Idempotency-Key": key} if key else {},
        )
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()

    def get(self, identifier):
        response = self.client.get("/api/v1/evaluations/" + identifier)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def process(self, job):
        self.assertTrue(self.client.portal.call(self.worker.process_one))
        return self.get(job["id"])

    def test_catalog_is_authenticated_bounded_metadata_and_has_no_registration_side_effect(self):
        response = self.client.get("/api/v1/evaluation-datasets")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["case_count"], 24)
        detail = self.client.get("/api/v1/evaluation-datasets/python-review-v1")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.json()["cases"]), 24)
        self.assertNotIn('"before":', detail.text)
        self.assertNotIn('"after":', detail.text)
        with self.store.database.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM evaluation_datasets").fetchone()[0], 0
            )
        self.assertEqual(self.client.get("/api/v1/evaluation-datasets/missing").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/evaluation-datasets?limit=101").status_code, 422)
        self.assertEqual(
            self.client.get("/api/v1/evaluation-datasets?offset=100").json()["items"], []
        )
        self.client.headers.pop("Authorization")
        self.assertIn(self.client.get("/api/v1/evaluation-datasets").status_code, (401, 403))

    def test_submission_pins_metadata_and_full_run_persists_without_repository_or_model(self):
        job = self.submit(split="all")
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["dataset_sha256"], job["dataset"]["sha256"])
        self.assertIsNone(job["result"])
        self.assertEqual(job["total_cases"], 24)
        self.assertEqual(job["processed_cases"], 0)
        with patch(
            "socket.socket", side_effect=AssertionError("Evaluation attempted network access")
        ):
            result = self.process(job)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["processed_cases"], 24)
        self.assertEqual(result["result"]["id"], job["id"])
        metrics = result["result"]["metrics"]
        self.assertEqual(
            (metrics["true_positives"], metrics["false_positives"], metrics["false_negatives"]),
            (8, 1, 7),
        )
        self.assertEqual(self.client.get("/api/v1/jobs").json()["total"], 0)
        self.assertEqual(self.client.get("/api/v1/repositories").json()["total"], 0)
        for text in (
            '"before":',
            '"after":',
            TOKEN,
            "fixture source must never execute",
            str(self.root),
        ):
            self.assertNotIn(text, json.dumps(result))
        raw = self.settings.database_file.read_bytes()
        self.assertNotIn(b"fixture source must never execute", raw)
        self.assertNotIn(TOKEN.encode(), raw)
        with self.store.database.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM evaluation_datasets").fetchone()[0], 1
            )

    def test_hash_conflict_extra_source_fields_and_model_options_do_not_enqueue(self):
        for options, expected in (
            ({"expected_sha256": "0" * 64}, 409),
            ({"provider": "local_model"}, 422),
            ({"root": "/tmp/anything"}, 422),
            ({"source": "print('untrusted')"}, 422),
            ({"timeout_seconds": 0}, 422),
            ({"timeout_seconds": True}, 422),
            ({"split": "unknown"}, 422),
        ):
            response = self.client.post(
                "/api/v1/evaluations", json={"dataset_id": "python-review-v1", **options}
            )
            self.assertEqual(response.status_code, expected, response.text)
        self.assertEqual(self.client.get("/api/v1/evaluations").json()["total"], 0)

    def test_idempotent_replay_conflict_and_concurrent_submissions(self):
        job = self.submit(key="evaluation-key-001")
        self.assertEqual(self.submit(key="evaluation-key-001")["id"], job["id"])
        conflict = self.client.post(
            "/api/v1/evaluations",
            json={"dataset_id": "python-review-v1", "split": "all"},
            headers={"Idempotency-Key": "evaluation-key-001"},
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["error"]["code"], "IDEMPOTENCY_CONFLICT")
        with ThreadPoolExecutor(max_workers=4) as pool:
            values = list(
                pool.map(lambda _: self.submit(key="evaluation-key-concurrent")["id"], range(4))
            )
        self.assertEqual(len(set(values)), 1)
        self.assertEqual(self.client.get("/api/v1/evaluations").json()["total"], 2)

    def test_listing_filters_pages_and_omits_report_and_case_manifest(self):
        first = self.submit()
        second = self.submit(split="held_out")
        page = self.client.get("/api/v1/evaluations?limit=1&offset=1").json()
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["items"][0]["id"], first["id"])
        self.assertNotIn("result", page["items"][0])
        self.assertNotIn("cases", page["items"][0]["dataset"])
        self.assertEqual(
            self.client.get("/api/v1/evaluations?split=held_out").json()["items"][0]["id"],
            second["id"],
        )
        self.assertEqual(
            self.client.get("/api/v1/evaluations?dataset_id=missing").json()["total"], 0
        )
        self.client.post(f"/api/v1/evaluations/{first['id']}/cancel")
        self.assertEqual(self.client.get("/api/v1/evaluations?status=cancelled").json()["total"], 1)
        self.assertEqual(self.client.get("/api/v1/evaluations?limit=51").status_code, 422)

    def test_queued_cancel_delete_retry_and_dataset_collection(self):
        job = self.submit()
        self.assertEqual(self.client.delete(f"/api/v1/evaluations/{job['id']}").status_code, 409)
        cancelled = self.client.post(f"/api/v1/evaluations/{job['id']}/cancel").json()
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertIsNone(cancelled["result"])
        retried = self.client.post(
            f"/api/v1/evaluations/{job['id']}/retry",
            headers={"Idempotency-Key": "evaluation-retry-key"},
        )
        self.assertEqual(retried.status_code, 202, retried.text)
        child = retried.json()
        self.assertEqual(child["retry_of"], job["id"])
        self.assertEqual(child["options"]["expected_sha256"], job["dataset_sha256"])
        self.assertEqual(
            self.client.delete(f"/api/v1/evaluations/{job['id']}").json()["deleted_datasets"], 0
        )
        self.assertIsNone(self.get(child["id"])["retry_of"])
        done = self.process(child)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(
            self.client.post(f"/api/v1/evaluations/{child['id']}/retry").status_code, 409
        )
        removed = self.client.delete(f"/api/v1/evaluations/{child['id']}").json()
        self.assertEqual(removed, {"deleted_evaluations": 1, "deleted_datasets": 1})
        self.assertEqual(self.client.get(f"/api/v1/evaluations/{child['id']}").status_code, 404)

    def test_running_cancellation_preserves_incomplete_report_and_known_issue_denominator(self):
        job = self.submit(split="all")
        started, release = threading.Event(), threading.Event()

        def paused(case, root, check):
            started.set()
            if not release.wait(5):
                raise RuntimeError("Test did not release evaluation")
            return collect_case(case, root, check)

        with patch("codetrace_backend.evaluation.runner.collect_case", side_effect=paused):
            future = self.client.portal.start_task_soon(self.worker.process_one)
            try:
                self.assertTrue(started.wait(3))
                requested = self.client.post(f"/api/v1/evaluations/{job['id']}/cancel")
                self.assertEqual(requested.status_code, 200)
                self.assertTrue(requested.json()["cancel_requested"])
            finally:
                release.set()
                future.result(5)
        result = self.get(job["id"])
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(result["result"]["status"], "cancelled")
        self.assertEqual(result["result"]["metrics"]["known_issues"], 15)
        self.assertEqual(result["result"]["metrics"]["false_negatives"], 15)
        self.assertEqual(result["processed_cases"], 1)

    def test_late_cancellation_wins_over_successful_report_commit(self):
        job = self.submit()
        original = self.worker.evaluator.run

        def completed_then_cancelled(value, cancel):
            report = original(value, cancel)
            self.store.cancel(value["id"])
            return report

        with patch.object(self.worker.evaluator, "run", side_effect=completed_then_cancelled):
            result = self.process(job)
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(result["result"])

    def test_dataset_or_backend_change_fails_without_running_new_inputs(self):
        job = self.submit()
        dataset, _ = load_dataset("python-review-v1")
        with patch(
            "codetrace_backend.evaluation.executor.load_dataset", return_value=(dataset, "0" * 64)
        ):
            result = self.process(job)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_code"], "EVALUATION_DATASET_CHANGED")
        self.assertIsNone(result["result"])
        job = self.submit()
        with self.store.database.connection() as connection:
            connection.execute(
                "UPDATE evaluation_jobs SET backend_version='0.14.0' WHERE id=?", (job["id"],)
            )
        result = self.process(job)
        self.assertEqual(result["error_code"], "EVALUATION_CONFIGURATION_CHANGED")

    def test_case_failure_is_persisted_as_failed_job_with_inspectable_partial_metrics(self):
        job = self.submit()
        with patch(
            "codetrace_backend.evaluation.runner.collect_case",
            side_effect=RuntimeError("private exception text"),
        ):
            result = self.process(job)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_code"], "EVALUATION_CASE_FAILED")
        self.assertEqual(result["result"]["status"], "completed_with_errors")
        self.assertEqual(result["result"]["metrics"]["completed_cases"], 0)
        self.assertEqual(result["result"]["metrics"]["known_issues"], 12)
        self.assertNotIn("private exception text", json.dumps(result))

    def test_timeout_persists_partial_report_and_keeps_every_selected_issue(self):
        job = self.submit(split="all")
        with patch(
            "codetrace_backend.evaluation.runner.collect_case",
            side_effect=ServiceError("EVALUATION_TIMEOUT", "private internal detail"),
        ):
            result = self.process(job)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_code"], "EVALUATION_TIMEOUT")
        self.assertEqual(result["result"]["status"], "timed_out")
        self.assertEqual(result["result"]["metrics"]["false_negatives"], 15)
        self.assertEqual(result["result"]["metrics"]["not_run_cases"], 23)

    def test_oversized_complete_response_is_failed_without_storing_an_unreadable_report(self):
        job = self.submit()
        with patch("codetrace_backend.evaluation.store.MAX_REPORT_BYTES", 512):
            result = self.process(job)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_code"], "EVALUATION_REPORT_TOO_LARGE")
        self.assertIsNone(result["result"])

    def test_graceful_shutdown_interrupts_evaluation_and_preserves_queued_work(self):
        job = self.submit()
        queued = self.submit()
        started, release = threading.Event(), threading.Event()

        def paused(case, root, check):
            started.set()
            if not release.wait(5):
                raise RuntimeError("Test did not release evaluation")
            return collect_case(case, root, check)

        with patch("codetrace_backend.evaluation.runner.collect_case", side_effect=paused):
            future = self.client.portal.start_task_soon(self.worker.process_one)
            try:
                self.assertTrue(started.wait(3))
                self.client.portal.call(self.worker.close)
                blocked = self.client.post(
                    "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
                )
                self.assertEqual(blocked.status_code, 503)
            finally:
                release.set()
                future.result(5)
        result = self.get(job["id"])
        self.assertEqual(result["status"], "interrupted")
        self.assertEqual(result["error_code"], "SERVICE_STOPPED")
        self.assertIsNone(result["result"])
        self.assertEqual(self.get(queued["id"])["status"], "queued")

    def test_corrupt_report_or_forged_report_identity_is_not_returned_as_valid(self):
        job = self.submit()
        result = self.process(job)
        with self.store.database.connection() as connection:
            connection.execute(
                "UPDATE evaluation_jobs SET result_json='invalid JSON' WHERE id=?", (job["id"],)
            )
        rejected = self.client.get(f"/api/v1/evaluations/{job['id']}")
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.json()["error"]["code"], "EVALUATION_UNAVAILABLE")
        self.assertEqual(self.client.get("/api/v1/evaluations").status_code, 200)
        another = self.submit()
        with patch.object(self.worker.evaluator, "run", return_value=result["result"]):
            rejected = self.process(another)
        self.assertEqual(rejected["status"], "failed")
        self.assertEqual(rejected["error_code"], "EVALUATION_RESULT_INVALID")
        self.assertIsNone(rejected["result"])

    def test_reviews_indexes_and_evaluations_use_one_fifo_and_shared_capacity(self):
        repo = make_repository(self.root / "repo")
        (repo / "sample.py").write_text("try:\n    work()\nexcept:\n    pass\n")
        repository = self.client.post(
            "/api/v1/repositories", json={"root": str(repo), "trusted": True}
        ).json()
        review = self.client.post(
            "/api/v1/reviews", json={"repository_id": repository["id"]}
        ).json()
        evaluation = self.submit()
        index = self.client.post(f"/api/v1/repositories/{repository['id']}/index", json={}).json()
        self.assertTrue(self.client.portal.call(self.worker.process_one))
        self.assertEqual(
            self.client.get("/api/v1/jobs/" + review["id"]).json()["status"], "completed"
        )
        self.assertEqual(self.get(evaluation["id"])["status"], "queued")
        self.process(evaluation)
        self.assertEqual(
            self.client.get("/api/v1/index-jobs/" + index["id"]).json()["status"], "queued"
        )
        self.assertTrue(self.client.portal.call(self.worker.process_one))
        self.assertEqual(
            self.client.get("/api/v1/index-jobs/" + index["id"]).json()["status"], "completed"
        )
        with patch("codetrace_backend.jobs_store.MAX_JOBS", 3):
            blocked = self.client.post(
                "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
            )
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.json()["error"]["code"], "JOB_LIMIT")
        self.assertEqual(git(repo, "show", ":sample.py"), b"value = 1\n")

    def test_running_evaluation_prevents_other_claims_and_queue_bound_counts_all_kinds(self):
        first = self.submit()
        with patch("codetrace_backend.jobs_store.MAX_PENDING", 1):
            response = self.client.post(
                "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
            )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "QUEUE_FULL")
        claimed = self.store.claim()
        self.assertEqual(claimed["id"], first["id"])
        self.assertIsNone(self.worker.store.claim())
        self.assertIsNone(self.worker.index_store.claim())
        self.assertIsNone(self.store.claim())

    def test_review_retention_and_repository_removal_preserve_evaluations(self):
        job = self.submit()
        result = self.process(job)
        self.client.delete("/api/v1/jobs")
        self.client.post("/api/v1/history/prune")
        self.assertEqual(self.get(job["id"]), result)
        self.assertEqual(self.client.get("/api/v1/repositories").json()["total"], 0)

    def test_cookie_origin_csrf_and_duplicate_keys_apply_to_evaluations(self):
        self.client.headers.pop("Authorization")
        signed = self.client.post(
            "/api/v1/session", json={"token": TOKEN}, headers={"Origin": self.settings.origin}
        )
        csrf = signed.json()["csrf_token"]
        self.assertEqual(
            self.client.post(
                "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/v1/evaluation-datasets").status_code, 403)
        headers = {"Origin": self.settings.origin, "X-CSRF-Token": csrf}
        response = self.client.post(
            "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}, headers=headers
        )
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(
            self.client.get("/api/v1/evaluation-datasets", headers=headers).status_code, 200
        )
        bad = self.client.post(
            "/api/v1/evaluations",
            json={"dataset_id": "python-review-v1"},
            headers={**headers, "Origin": "https://example.test"},
        )
        self.assertEqual(bad.status_code, 403)
        self.client.headers["Authorization"] = "Bearer " + TOKEN
        duplicate = self.client.post(
            "/api/v1/evaluations",
            json={"dataset_id": "python-review-v1"},
            headers=[("Idempotency-Key", "one-valid-key"), ("Idempotency-Key", "two-valid-keys")],
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_dataset_version_cap_is_transactional(self):
        with patch("codetrace_backend.evaluation.store.MAX_DATASETS", 0):
            response = self.client.post(
                "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
            )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "EVALUATION_DATASET_LIMIT")
        self.assertEqual(self.client.get("/api/v1/evaluations").json()["total"], 0)


class EvaluationRecoveryTests(unittest.TestCase):
    def test_completed_report_and_queued_jobs_survive_restart_running_becomes_interrupted(self):
        with tempfile.TemporaryDirectory() as temporary:
            settings = Settings(Path(temporary) / "state")
            headers = {"Authorization": "Bearer " + TOKEN}
            app = create_app(settings, TOKEN, start_review_worker=False)
            with TestClient(app, base_url=settings.origin, headers=headers) as client:
                complete = client.post(
                    "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
                ).json()
                client.portal.call(app.state.review_worker.process_one)
                original = client.get("/api/v1/evaluations/" + complete["id"]).json()
                running = client.post(
                    "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
                ).json()
                queued = client.post(
                    "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
                ).json()
                self.assertEqual(
                    app.state.review_worker.evaluation_store.claim()["id"], running["id"]
                )
            app = create_app(settings, TOKEN, start_review_worker=False)
            with TestClient(app, base_url=settings.origin, headers=headers) as client:
                self.assertEqual(
                    client.get("/api/v1/evaluations/" + complete["id"]).json(), original
                )
                self.assertEqual(
                    client.get("/api/v1/evaluations/" + running["id"]).json()["status"],
                    "interrupted",
                )
                self.assertEqual(
                    client.get("/api/v1/evaluations/" + queued["id"]).json()["status"], "queued"
                )
                client.portal.call(app.state.review_worker.process_one)
                self.assertEqual(
                    client.get("/api/v1/evaluations/" + queued["id"]).json()["status"], "completed"
                )

    def test_schema7_upgrade_creates_private_backup_and_preserves_existing_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            settings = Settings(root / "state")
            repo = make_repository(root / "repo")
            (repo / "sample.py").write_text("try:\n    work()\nexcept:\n    pass\n")
            headers = {"Authorization": "Bearer " + TOKEN}
            with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:7]):
                app = create_app(settings, TOKEN, start_review_worker=False)
                with TestClient(app, base_url=settings.origin, headers=headers) as client:
                    repository = client.post(
                        "/api/v1/repositories", json={"root": str(repo), "trusted": True}
                    ).json()
                    review = client.post(
                        "/api/v1/reviews",
                        json={"repository_id": repository["id"]},
                        headers={"Idempotency-Key": "evaluation-upgrade-review-key"},
                    ).json()
                    client.portal.call(app.state.review_worker.process_one)
                    original = client.get("/api/v1/jobs/" + review["id"]).json()
                    finding = original["result"]["findings"][0]["id"]
                    feedback = client.put(
                        f"/api/v1/jobs/{review['id']}/findings/{finding}/feedback",
                        json={"rating": "useful"},
                    ).json()
                    label = client.post(
                        "/api/v1/provenance/labels",
                        json={
                            "repository_id": repository["id"],
                            "scope": "unstaged",
                            "snapshot_hash": original["snapshot_hash"],
                            "path": "sample.py",
                            "label": "user_labelled_ai",
                        },
                    )
                    self.assertEqual(label.status_code, 201, label.text)
                    label = label.json()
                    policy = {"max_age_days": None, "max_terminal_jobs": 25}
                    self.assertEqual(
                        client.put("/api/v1/history/retention", json=policy).status_code, 200
                    )
                    index = client.post(
                        f"/api/v1/repositories/{repository['id']}/index", json={}
                    ).json()
                    client.portal.call(app.state.review_worker.process_one)
                    index = client.get("/api/v1/index-jobs/" + index["id"]).json()
            database = Database(settings.database_file)
            database.initialise()
            self.assertEqual(database.status()["schema_version"], 9)
            backups = list(settings.data_dir.glob("*.v7.*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)
            with closing(sqlite3.connect(backups[0])) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 7)
            app = create_app(settings, TOKEN, start_review_worker=False)
            with TestClient(app, base_url=settings.origin, headers=headers) as client:
                self.assertEqual(client.get("/api/v1/jobs/" + review["id"]).json(), original)
                self.assertEqual(
                    client.get("/api/v1/jobs/" + review["id"] + "/feedback").json()["items"],
                    [feedback],
                )
                self.assertEqual(client.get("/api/v1/index-jobs/" + index["id"]).json(), index)
                labels = client.get(
                    f"/api/v1/repositories/{repository['id']}/provenance/labels"
                ).json()
                self.assertEqual(labels["items"], [label])
                self.assertEqual(client.get("/api/v1/history/retention").json(), policy)
                replay = client.post(
                    "/api/v1/reviews",
                    json={"repository_id": repository["id"]},
                    headers={"Idempotency-Key": "evaluation-upgrade-review-key"},
                )
                self.assertEqual(replay.json()["id"], review["id"])
                self.assertEqual(
                    client.post(
                        "/api/v1/evaluations", json={"dataset_id": "python-review-v1"}
                    ).status_code,
                    202,
                )


class EvaluationCliIntegrationTests(unittest.TestCase):
    setUp = test_cli.CliIntegrationTests.setUp
    cli = test_cli.CliIntegrationTests.cli
    start_server = test_cli.CliIntegrationTests.start_server

    def test_real_service_cli_idempotency_wait_export_restart_and_confirmed_deletion(self):
        process, _ = self.start_server()
        catalog = self.cli("evaluations", extra=("catalog", "--dataset-id", "python-review-v1"))
        self.assertEqual(catalog.returncode, 0, catalog.stderr)
        digest = json.loads(catalog.stdout)["sha256"]
        options = (
            "start",
            "python-review-v1",
            "--split",
            "all",
            "--expected-sha256",
            digest,
            "--idempotency-key",
            "persistent-evaluation-cli-key",
        )
        submitted = self.cli("evaluations", extra=options)
        self.assertEqual(submitted.returncode, 0, submitted.stderr)
        job = json.loads(submitted.stdout)
        replay = self.cli("evaluations", extra=options)
        self.assertEqual(json.loads(replay.stdout)["id"], job["id"])
        output = self.root / "evaluation-results.json"
        waited = self.cli(
            "evaluations",
            extra=("wait", job["id"], "--timeout", "60", "--output", str(output)),
            timeout=75,
        )
        self.assertEqual(waited.returncode, 0, waited.stderr)
        saved = json.loads(waited.stdout)
        self.assertEqual(saved, json.loads(output.read_text()))
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertEqual(saved["result"]["metrics"]["false_negatives"], 7)
        self.assertEqual(saved["backend_version"], __version__)
        self.assertEqual(self.cli("stop").returncode, 0)
        process.wait(5)
        self.start_server()
        shown = self.cli("evaluations", extra=("show", job["id"]))
        self.assertEqual(json.loads(shown.stdout), saved)
        listing = self.cli("evaluations", extra=("list", "--status", "completed", "--split", "all"))
        self.assertEqual(json.loads(listing.stdout)["total"], 1)
        refused = self.cli("evaluations", extra=("delete", job["id"]))
        self.assertEqual(refused.returncode, 1)
        self.assertIn("CONFIRMATION_REQUIRED", refused.stderr)
        deleted = self.cli("evaluations", extra=("delete", job["id"], "--yes"))
        self.assertEqual(deleted.returncode, 0, deleted.stderr)
        self.assertEqual(json.loads(deleted.stdout)["deleted_evaluations"], 1)
        self.assertEqual(self.cli("evaluations", extra=("show", job["id"])).returncode, 1)
        self.assertTrue(output.exists())
