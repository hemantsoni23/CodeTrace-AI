import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import test_evaluation_service as service_tests
from model_fixtures import MODEL, OUTPUT, ModelServer

from codetrace_backend.evaluation.datasets import load_dataset
from codetrace_backend.evaluation.runner import run_dataset
from codetrace_backend.evaluation.schemas import EvaluationCreate
from codetrace_backend.evaluation.store import checked_report
from codetrace_backend.jobs_store import fingerprint
from codetrace_backend.storage import MIGRATIONS, Database


class ModelEvaluationTests(unittest.TestCase):
    setUp = service_tests.EvaluationApiTests.setUp
    submit = service_tests.EvaluationApiTests.submit
    process = service_tests.EvaluationApiTests.process
    get = service_tests.EvaluationApiTests.get

    def test_running_model_cancel_and_total_deadline_discard_inflight_findings(self):
        job, runtime = self.model_job(answers=['{"findings":[]}'])
        runtime.delay = 0.4
        thread = threading.Thread(target=lambda: self.client.portal.call(self.worker.process_one))
        thread.start()
        self.addCleanup(thread.join, 10)
        self.assertTrue(runtime.chat_started.wait(5))
        self.assertEqual(
            self.client.post(f"/api/v1/evaluations/{job['id']}/cancel").status_code, 200
        )
        thread.join(10)
        self.assertFalse(thread.is_alive())
        cancelled = self.get(job["id"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["result"]["metrics"]["findings"], 0)
        self.assertIsNone(cancelled["judgment_summary"]["recall"])
        options = dict(job["options"], timeout_seconds=1)
        timed = self.process(
            self.submit(**{key: value for key, value in options.items() if key != "dataset_id"})
        )
        self.assertEqual(timed["status"], "failed")
        self.assertEqual(timed["error_code"], "EVALUATION_TIMEOUT")
        self.assertGreater(timed["result"]["metrics"]["not_run_cases"], 0)
        self.assertIsNone(timed["result"]["metrics"]["recall"])

    def test_model_drift_stops_remaining_cases_without_mixing_identities(self):
        dataset, digest = load_dataset("python-review-v1")
        options = EvaluationCreate(
            dataset_id=dataset.id,
            provider="local_model",
            local_model={"model": MODEL, "local_only": True},
        ).model_dump(mode="json")
        from codetrace_backend.providers import LocalModelProvider

        real = LocalModelProvider.review
        calls = []

        async def changing(provider, snapshot, cancel, stage, prepared=None):
            value = await real(provider, dict(snapshot, files=[]), cancel, stage)
            value.update(
                model_digest=("a" if not calls else "b") * 64, runtime_version="fixture-version"
            )
            calls.append(value)
            return value

        with patch.object(LocalModelProvider, "review", changing):
            report = run_dataset(dataset, digest, model_options=options)
        self.assertEqual(report["status"], "completed_with_errors")
        self.assertEqual(report["cases"][1]["error_code"], "EVALUATION_MODEL_CHANGED")
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(case["status"] == "not_run" for case in report["cases"][2:]))

    def test_schema8_idempotent_request_replays_after_upgrade_and_judgments_survive_restart(self):
        job = self.submit(key="schema8-original-key")
        original_options = {
            key: value
            for key, value in job["options"].items()
            if key not in {"local_model", "context", "case_ids"}
        }
        with self.store.database.connection() as connection:
            connection.execute(
                "UPDATE evaluation_jobs SET options_json=?,request_hash=?,backend_version=? WHERE id=?",
                (
                    json.dumps(original_options),
                    fingerprint(dict(request=original_options, retry_of=None)),
                    "0.15.0",
                    job["id"],
                ),
            )
        replay = self.submit(key="schema8-original-key")
        self.assertEqual(replay["id"], job["id"])
        self.assertEqual(replay["backend_version"], "0.15.0")
        self.assertEqual(self.process(replay)["error_code"], "EVALUATION_CONFIGURATION_CHANGED")
        model, _ = self.model_job(answers=['{"findings":[]}'])
        model = self.process(model)
        judged = self.judge(model, "typed-handler", []).json()
        self.store.database.initialise()
        self.assertEqual(self.get(model["id"])["judgments"], judged["judgments"])
        self.assertEqual(self.get(model["id"])["result"], model["result"])

    def model_job(self, *, context="diff_only", answers=None):
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        runtime.answers = answers or [json.dumps(OUTPUT), '{"findings":[]}']
        job = self.submit(
            provider="local_model",
            context={"mode": context},
            local_model={
                "runtime_url": runtime.origin,
                "model": MODEL,
                "local_only": True,
                "timeout_seconds": 5,
                "max_context_bytes": 8192,
            },
        )
        return job, runtime

    def test_subset_pins_case_selection_and_retains_whole_dataset_metadata(self):
        job = self.process(self.submit(case_ids=["new-bare-handler"]))
        self.assertEqual(job["total_cases"], 1)
        self.assertEqual(job["dataset"]["case_count"], 24)
        self.assertEqual(job["result"]["metrics"]["cases"], 1)
        self.assertEqual(job["result"]["configuration"]["case_ids"], ["new-bare-handler"])
        for ids in (["missing"], ["new-bare-handler", "new-bare-handler"], ["async-handler"]):
            response = self.client.post(
                "/api/v1/evaluations", json={"dataset_id": "python-review-v1", "case_ids": ids}
            )
            self.assertEqual(response.status_code, 422)

    def test_duplicate_issue_assignments_and_concurrent_edits_cannot_double_credit(self):
        output = dict(
            findings=[
                OUTPUT["findings"][0],
                dict(OUTPUT["findings"][0], title="Second independent suggestion"),
            ]
        )
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        runtime.answers = [json.dumps(output)]
        job = self.process(
            self.submit(
                case_ids=["new-bare-handler"],
                provider="local_model",
                local_model={"runtime_url": runtime.origin, "model": MODEL, "local_only": True},
            )
        )
        findings = job["result"]["cases"][0]["findings"]
        issue = job["dataset"]["cases"][0]["issues"][0]["id"]
        decisions = [
            dict(finding_id=finding["id"], verdict="match", issue_id=issue) for finding in findings
        ]
        self.assertEqual(self.judge(job, "new-bare-handler", decisions).status_code, 422)
        decisions[1].update(verdict="false_positive", issue_id=None)
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(
                executor.map(
                    lambda _: self.judge(job, "new-bare-handler", decisions).status_code, range(2)
                )
            )
        self.assertEqual(sorted(responses), [200, 409])
        human = self.get(job["id"])["judgment_summary"]
        self.assertEqual(
            (human["true_positives"], human["false_positives"], human["false_negatives"]), (1, 1, 0)
        )
        self.assertEqual(human["precision"], 0.5)

    def judge(self, job, case, decisions, revision=0):
        return self.client.put(
            f"/api/v1/evaluations/{job['id']}/cases/{case}/judgment",
            json=dict(expected_revision=revision, decisions=decisions),
        )

    def test_real_provider_records_model_context_but_never_automatic_quality(self):
        job, runtime = self.model_job(context="diff_ast")
        job = self.process(job)
        self.assertEqual(job["status"], "completed", job["error_code"])
        report = job["result"]
        self.assertEqual(report["metrics"]["findings"], 1)
        for key in ("precision", "recall", "true_positives", "false_positives", "false_negatives"):
            self.assertIsNone(report["metrics"][key])
        case = report["cases"][0]
        self.assertEqual(case["reviewer"]["model_digest"], "b" * 64)
        self.assertEqual(case["reviewer"]["runtime_version"], "fixture-ollama")
        self.assertEqual(case["reviewer"]["context_selection"]["requested"], "diff_ast")
        self.assertEqual(case["findings"][0]["rule_id"], "LLM001")
        self.assertFalse(case["score"]["scored"])
        self.assertIsNone(case["score"]["true_positives"])
        self.assertFalse(job["judgment_summary"]["complete"])
        self.assertGreater(
            len([request for request in runtime.requests if request[1] == "/api/chat"]), 1
        )
        self.assertEqual(self.client.get("/api/v1/repositories").json()["total"], 0)
        self.assertNotIn(str(self.root), json.dumps(job))

    def test_all_case_judgments_zero_findings_uncertainty_duplicates_and_metrics(self):
        job, _ = self.model_job()
        job = self.process(job)
        first = job["result"]["cases"][0]
        finding_id = first["findings"][0]["id"]
        decision = dict(finding_id=finding_id, verdict="match", issue_id="hidden-failure")
        # Issue identities are dataset-specific and are not inferred from coordinates.
        issue = job["dataset"]["cases"][0]["issues"][0]["id"]
        decision["issue_id"] = issue
        self.assertEqual(self.judge(job, first["id"], []).status_code, 422)
        self.assertEqual(self.judge(job, first["id"], [decision, decision]).status_code, 422)
        self.assertEqual(
            self.judge(job, first["id"], [dict(decision, issue_id="missing")]).status_code, 422
        )
        response = self.judge(job, first["id"], [dict(finding_id=finding_id, verdict="uncertain")])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["judgment_summary"]["uncertain_findings"], 1)
        self.assertEqual(self.judge(job, first["id"], [decision]).status_code, 409)
        job = self.judge(job, first["id"], [decision], 1).json()
        for outcome in job["result"]["cases"][1:]:
            if outcome["label"] != "ambiguous":
                response = self.judge(job, outcome["id"], [])
                self.assertEqual(response.status_code, 200, response.text)
                job = response.json()
        human = job["judgment_summary"]
        self.assertTrue(human["complete"])
        self.assertEqual(
            (human["true_positives"], human["false_positives"], human["false_negatives"]),
            (1, 0, 11),
        )
        self.assertEqual(human["precision"], 1)
        self.assertEqual(human["recall"], 1 / 12)
        self.assertIsNone(job["result"]["metrics"]["precision"])
        response = self.client.delete(
            f"/api/v1/evaluations/{job['id']}/cases/{first['id']}/judgment?expected_revision=2"
        )
        self.assertEqual(response.status_code, 200, response.text)
        cleared = response.json()
        self.assertIsNone(cleared["judgment_summary"]["precision"])
        self.assertEqual(
            next(item for item in cleared["judgments"] if item["case_id"] == first["id"])[
                "revision"
            ],
            3,
        )
        self.assertEqual(self.judge(job, first["id"], [decision], 0).status_code, 409)
        self.assertEqual(self.judge(job, first["id"], [decision], 3).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/v1/evaluations/{job['id']}").status_code, 200)
        with self.store.database.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM evaluation_judgments").fetchone()[0], 0
            )

    def test_evidence_is_pinned_explicit_synthetic_source_and_not_persisted(self):
        job = self.process(self.submit())
        path = f"/api/v1/evaluations/{job['id']}/cases/new-bare-handler/evidence"
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["dataset_sha256"], job["dataset_sha256"])
        self.assertIn("before", response.json()["files"][0])
        with patch(
            "codetrace_backend.evaluation.judgments.load_dataset",
            return_value=(load_dataset("python-review-v1")[0], "a" * 64),
        ):
            self.assertEqual(self.client.get(path).status_code, 409)
        self.assertEqual(self.judge(job, "new-bare-handler", []).status_code, 409)
        self.client.headers.pop("Authorization")
        self.assertIn(self.client.get(path).status_code, (401, 403))

    def test_related_mode_uses_isolated_production_index_and_actual_context(self):
        dataset, digest = load_dataset("python-review-v1")
        dataset = dataset.model_copy(
            update={
                "cases": [
                    next(case for case in dataset.cases if case.id == "outside-diff-contract")
                ]
            }
        )
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        runtime.answers = ['{"findings":[]}']
        options = EvaluationCreate(
            dataset_id=dataset.id,
            provider="local_model",
            local_model={"runtime_url": runtime.origin, "model": MODEL, "local_only": True},
            context={"mode": "related"},
        ).model_dump(mode="json")
        report = run_dataset(dataset, digest, model_options=options)
        self.assertEqual(report["status"], "completed", report)
        selection = report["cases"][0]["reviewer"]["context_selection"]
        self.assertEqual(selection["requested"], "related")
        self.assertEqual(selection["effective"], "related")
        self.assertEqual(selection["related_files"], 1)
        self.assertTrue(any(item["path"] == "policy.py" for item in selection["items"]))
        self.assertLessEqual(selection["input_bytes"], 8192)
        chat = next(body for _, path, body, _ in runtime.requests if path == "/api/chat")
        self.assertIn("policy.py", chat["messages"][1]["content"])
        self.assertNotIn("ground_truth", chat["messages"][1]["content"])
        self.assertEqual(self.client.get("/api/v1/repositories").json()["total"], 0)

    def test_invalid_model_output_deadline_and_cancellation_keep_quality_unscored(self):
        job, runtime = self.model_job(answers=['{"findings":[{"path":"../../secret"}]}'])
        runtime.delay = 0.01
        result = self.process(job)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_code"], "EVALUATION_CASE_FAILED")
        self.assertIsNone(result["result"]["metrics"]["precision"])
        self.assertGreater(result["judgment_summary"]["pending_cases"], 0)
        self.assertEqual(self.judge(result, "new-bare-handler", []).status_code, 409)
        queued, _ = self.model_job()
        self.client.post(f"/api/v1/evaluations/{queued['id']}/cancel")
        self.assertEqual(self.get(queued["id"])["status"], "cancelled")

    def test_corrupt_or_forged_judgments_and_automatic_model_scores_are_refused(self):
        job, _ = self.model_job()
        job = self.process(job)
        forged = copy.deepcopy(job["result"])
        forged["cases"][0]["score"]["true_positives"] = 1
        with self.assertRaises(ValueError):
            checked_report(forged, job)
        with self.store.database.connection() as connection:
            connection.execute(
                "INSERT INTO evaluation_judgments VALUES (?,?,?,?,?)",
                (job["id"], "new-bare-handler", 1, "[]", job["created_at"]),
            )
        response = self.client.get("/api/v1/evaluations/" + job["id"])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "EVALUATION_UNAVAILABLE")

    def test_write_auth_csrf_origin_and_explicit_model_constraints(self):
        for options in (
            {"provider": "local_model"},
            {"context": {"mode": "related"}},
            {"provider": "local_model", "local_model": {"model": MODEL, "local_only": False}},
            {
                "provider": "local_model",
                "local_model": {
                    "model": MODEL,
                    "local_only": True,
                    "runtime_url": "https://example.com",
                },
            },
        ):
            response = self.client.post(
                "/api/v1/evaluations", json={"dataset_id": "python-review-v1", **options}
            )
            self.assertEqual(response.status_code, 422)
        job, _ = self.model_job()
        job = self.process(job)
        path = f"/api/v1/evaluations/{job['id']}/cases/typed-handler/judgment"
        self.client.headers.pop("Authorization")
        self.assertIn(
            self.client.put(path, json=dict(expected_revision=0, decisions=[])).status_code,
            (401, 403),
        )
        response = self.client.post(
            "/api/v1/session",
            json={"token": service_tests.TOKEN},
            headers={"Origin": self.settings.origin},
        )
        csrf = response.json()["csrf_token"]
        self.assertEqual(
            self.client.put(
                path,
                json=dict(expected_revision=0, decisions=[]),
                headers={"Origin": self.settings.origin},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.put(
                path,
                json=dict(expected_revision=0, decisions=[]),
                headers={"Origin": "https://example.com", "X-CSRF-Token": csrf},
            ).status_code,
            403,
        )
        response = self.client.put(
            path,
            json=dict(expected_revision=0, decisions=[]),
            headers={"Origin": self.settings.origin, "X-CSRF-Token": csrf},
        )
        self.assertEqual(response.status_code, 200, response.text)

    def test_schema8_upgrade_preserves_original_evaluations_and_private_backup(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        database = Database(root / "state.sqlite3")
        with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:8]):
            database.initialise()
        with database.connection() as connection:
            connection.execute(
                "INSERT INTO evaluation_datasets VALUES (?,?,?,?,?)",
                ("a" * 64, "old", 1, "{}", "original"),
            )
        database.initialise()
        self.assertEqual(database.status()["schema_version"], 9)
        backup = list(root.glob("*.v8.*.bak"))
        self.assertEqual(len(backup), 1)
        self.assertEqual(backup[0].stat().st_mode & 0o777, 0o600)
        with database.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT created_at FROM evaluation_datasets").fetchone()[0],
                "original",
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM evaluation_judgments").fetchone()[0], 0
            )


class ModelEvaluationCliTests(unittest.TestCase):
    setUp = service_tests.EvaluationCliIntegrationTests.setUp
    cli = service_tests.EvaluationCliIntegrationTests.cli
    start_server = service_tests.EvaluationCliIntegrationTests.start_server

    def test_installed_service_model_subset_cli_requires_confirmation_and_exports_original_options(
        self,
    ):
        self.start_server()
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        runtime.answers = ['{"findings":[]}']
        options = (
            "start",
            "python-review-v1",
            "--provider",
            "local_model",
            "--model",
            MODEL,
            "--runtime-url",
            runtime.origin,
            "--case",
            "outside-diff-contract",
            "--context-mode",
            "related",
            "--idempotency-key",
            "model-subset-cli",
        )
        refused = self.cli("evaluations", extra=options)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("EVALUATION_OPTIONS_INVALID", refused.stderr)
        self.assertEqual(runtime.requests, [])
        submitted = self.cli("evaluations", extra=(*options, "--confirm-local-only"))
        self.assertEqual(submitted.returncode, 0, submitted.stderr)
        job = json.loads(submitted.stdout)
        waited = self.cli("evaluations", extra=("wait", job["id"], "--timeout", "30"), timeout=40)
        self.assertEqual(waited.returncode, 0, waited.stderr)
        result = json.loads(waited.stdout)
        self.assertEqual(result["options"]["case_ids"], ["outside-diff-contract"])
        self.assertEqual(result["total_cases"], 1)
        self.assertEqual(
            result["result"]["cases"][0]["reviewer"]["context_selection"]["effective"], "related"
        )
        self.assertIsNone(result["result"]["metrics"]["precision"])
