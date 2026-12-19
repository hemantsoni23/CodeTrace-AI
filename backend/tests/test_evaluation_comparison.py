import copy
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

import test_cli
import test_evaluation_service as evaluation_tests
from model_fixtures import MODEL, OUTPUT, ModelServer

from codetrace_backend.evaluation.comparison import EvaluationComparisonService
from codetrace_backend.evaluation.scoring import aggregate


class EvaluationComparisonTests(unittest.TestCase):
    setUp = evaluation_tests.EvaluationApiTests.setUp
    submit = evaluation_tests.EvaluationApiTests.submit
    process = evaluation_tests.EvaluationApiTests.process
    get = evaluation_tests.EvaluationApiTests.get

    def run_case(self, **options):
        return self.process(self.submit(case_ids=["new-bare-handler"], **options))

    def comparison(self, baseline, candidate):
        return self.client.get(
            "/api/v1/evaluations/compare",
            params={"baseline_id": baseline["id"], "candidate_id": candidate["id"]},
        )

    def write_report(self, job, report):
        with self.store.database.connection() as connection:
            connection.execute(
                "UPDATE evaluation_jobs SET result_json=? WHERE id=?",
                (json.dumps(report), job["id"]),
            )

    def model_pair(self):
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        runtime.answers = [json.dumps(OUTPUT), '{"findings":[]}']
        model = dict(runtime_url=runtime.origin, model=MODEL, local_only=True)
        a = self.run_case(provider="local_model", local_model=model)
        b = self.run_case(provider="local_model", local_model=model, context={"mode": "diff_ast"})
        self.assertEqual((a["status"], b["status"]), ("completed", "completed"))
        return a, b

    def judge(self, job, decisions):
        response = self.client.put(
            f"/api/v1/evaluations/{job['id']}/cases/new-bare-handler/judgment",
            json=dict(expected_revision=0, decisions=decisions),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_deterministic_comparison_metrics_and_reverse_direction_without_source_access(self):
        a, b = self.run_case(), self.run_case()
        with (
            patch(
                "codetrace_backend.evaluation.datasets.load_dataset",
                side_effect=AssertionError("Comparison read installed sources"),
            ),
            patch(
                "codetrace.repository.Repository.collect",
                side_effect=AssertionError("Comparison read Git"),
            ),
            patch(
                "codetrace_backend.providers.LocalModelProvider.review",
                side_effect=AssertionError("Comparison called a model"),
            ),
        ):
            response = self.comparison(a, b)
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertEqual(report["selected_cases"], 1)
        self.assertEqual(report["dataset"]["case_count"], 24)
        self.assertTrue(report["quality_comparable"])
        self.assertEqual(report["quality_blockers"], [])
        self.assertTrue(all(item["delta"] in (0, None) for item in report["quality_deltas"]))
        self.assertEqual(report["baseline"]["quality"]["basis"], "deterministic_proxy")
        reversed_report = self.comparison(b, a).json()
        for left, right in zip(
            report["structural_deltas"], reversed_report["structural_deltas"], strict=True
        ):
            self.assertEqual(left["name"], right["name"])
            self.assertEqual(left["delta"], -right["delta"] if right["delta"] is not None else None)
        for value in (
            '"before":',
            '"after":',
            '"description":',
            str(self.root),
            evaluation_tests.TOKEN,
        ):
            self.assertNotIn(value, response.text)

    def test_same_selection_can_have_different_request_split_without_silent_intersection(self):
        a, b = self.run_case(), self.run_case(split="all")
        report = self.comparison(a, b).json()
        self.assertEqual(report["selected_cases"], 1)
        self.assertIn("request.split", report["configuration_differences"])
        other = self.process(self.submit(case_ids=["typed-handler"]))
        response = self.comparison(a, other)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "EVALUATION_COMPARISON_INPUT_MISMATCH")

    def test_pending_uncertain_and_cleared_model_judgments_never_produce_quality_deltas(self):
        a, b = self.model_pair()
        initial = self.comparison(a, b).json()
        self.assertFalse(initial["quality_comparable"])
        self.assertEqual(
            initial["quality_blockers"],
            ["baseline_quality_incomplete", "candidate_quality_incomplete"],
        )
        finding = a["result"]["cases"][0]["findings"][0]
        self.judge(a, [dict(finding_id=finding["id"], verdict="uncertain")])
        self.judge(b, [])
        report = self.comparison(a, b).json()
        self.assertFalse(report["quality_comparable"])
        self.assertTrue(all(item["delta"] is None for item in report["quality_deltas"]))
        self.assertEqual(report["baseline"]["quality"]["uncertain_findings"], 1)
        self.assertEqual(report["cases"][0]["baseline"]["judgment_revision"], 1)
        self.client.delete(
            f"/api/v1/evaluations/{b['id']}/cases/new-bare-handler/judgment?expected_revision=1"
        )
        cleared = self.comparison(a, b).json()
        self.assertEqual(cleared["candidate"]["quality"]["pending_cases"], 1)
        self.assertEqual(cleared["cases"][0]["candidate"]["judgment_revision"], 2)

    def test_complete_model_judgments_compare_despite_context_differences(self):
        a, b = self.model_pair()
        finding = a["result"]["cases"][0]["findings"][0]
        issue = a["dataset"]["cases"][0]["issues"][0]["id"]
        self.judge(a, [dict(finding_id=finding["id"], verdict="match", issue_id=issue)])
        self.judge(b, [])
        report = self.comparison(a, b).json()
        self.assertTrue(report["quality_comparable"])
        metrics = {item["name"]: item for item in report["quality_deltas"]}
        self.assertEqual(metrics["true_positives"]["delta"], -1)
        self.assertEqual(metrics["false_negatives"]["delta"], 1)
        self.assertEqual(metrics["recall"]["delta"], -1)
        self.assertIsNone(metrics["precision"]["delta"])
        self.assertIn("request.context", report["configuration_differences"])
        self.assertEqual(report["cases"][0]["baseline"]["model_digest"], "b" * 64)
        self.assertEqual(report["cases"][0]["candidate"]["requested_context"], "diff_ast")
        self.assertIsNone(report["candidate"]["metrics"]["precision"])

    def test_proxy_and_human_methods_are_displayed_but_not_subtracted(self):
        a, b = self.model_pair()
        self.judge(b, [])
        deterministic = self.run_case()
        report = self.comparison(deterministic, b).json()
        self.assertEqual(report["quality_blockers"], ["different_scoring_methods"])
        self.assertTrue(report["baseline"]["quality"]["available"])
        self.assertTrue(report["candidate"]["quality"]["available"])
        self.assertTrue(all(item["delta"] is None for item in report["quality_deltas"]))

    def test_ambiguous_cases_and_zero_denominators_remain_explicit(self):
        a = self.process(self.submit(case_ids=["invalid-syntax"]))
        b = self.process(self.submit(case_ids=["invalid-syntax"]))
        report = self.comparison(a, b).json()
        self.assertEqual(report["ambiguous_cases"], 1)
        self.assertEqual(report["known_issues"], 0)
        self.assertIsNone(report["baseline"]["quality"]["precision"])
        self.assertIsNone(report["cases"][0]["baseline"]["true_positives"])
        self.assertEqual(report["baseline"]["metrics"]["no_checks_cases"], 1)

    def test_partial_terminal_report_retains_structural_denominators_without_quality(self):
        a = self.run_case()
        b = self.submit(case_ids=["new-bare-handler"])
        with patch("codetrace_backend.evaluation.runner.analyze", side_effect=OSError()):
            b = self.process(b)
        self.assertEqual(b["status"], "failed")
        report = self.comparison(a, b).json()
        self.assertFalse(report["quality_comparable"])
        self.assertEqual(report["candidate"]["metrics"]["known_issues"], 1)
        self.assertEqual(report["candidate"]["metrics"]["failed_cases"], 1)
        self.assertEqual(report["cases"][0]["candidate"]["status"], "failed")

    def test_missing_same_queued_and_no_report_cases_have_safe_errors(self):
        a, b = self.run_case(), self.submit()
        cases = [
            (a, a, "EVALUATION_COMPARISON_SAME_RUN"),
            (a, b, "EVALUATION_COMPARISON_NO_REPORT"),
        ]
        for first, second, code in cases:
            response = self.comparison(first, second)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(self.comparison(a, dict(id=str(uuid4()))).status_code, 404)
        self.assertEqual(
            self.client.get(
                "/api/v1/evaluations/compare?baseline_id=bad&candidate_id=bad"
            ).status_code,
            422,
        )
        self.client.post(f"/api/v1/evaluations/{b['id']}/cancel")
        self.assertEqual(self.comparison(a, b).status_code, 409)

    def test_corrupt_scores_finding_identity_snapshots_and_dataset_mismatch_are_refused(self):
        a, b = self.run_case(), self.run_case()
        report = copy.deepcopy(b["result"])
        report["cases"][0]["findings"][0]["snapshot_hash"] = "f" * 64
        self.write_report(b, report)
        response = self.comparison(a, b)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "EVALUATION_COMPARISON_UNAVAILABLE")
        report["cases"][0]["snapshot_hash"] = "f" * 64
        self.write_report(b, report)
        self.assertEqual(
            self.comparison(a, b).json()["error"]["code"], "EVALUATION_COMPARISON_INPUT_MISMATCH"
        )
        self.write_report(b, b["result"])
        forged = copy.deepcopy(b["result"])
        forged["cases"][0]["score"]["false_positives"] = 9
        forged["metrics"] = aggregate(forged["cases"])
        self.write_report(b, forged)
        self.assertEqual(
            self.comparison(a, b).json()["error"]["code"], "EVALUATION_COMPARISON_UNAVAILABLE"
        )
        with self.store.database.connection() as connection:
            connection.execute(
                "UPDATE evaluation_jobs SET result_json=? WHERE id=?",
                ('{"private":"untrusted malformed result"}', b["id"]),
            )
        response = self.comparison(a, b)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("untrusted malformed result", response.text)

    def test_auth_origin_read_proof_and_response_bound(self):
        a, b = self.run_case(), self.run_case()
        self.client.headers.pop("Authorization")
        self.assertIn(self.comparison(a, b).status_code, (401, 403))
        session = self.client.post(
            "/api/v1/session",
            json={"token": evaluation_tests.TOKEN},
            headers={"Origin": self.settings.origin},
        )
        self.assertEqual(session.status_code, 201)
        self.assertEqual(self.comparison(a, b).status_code, 403)
        path = f"/api/v1/evaluations/compare?baseline_id={a['id']}&candidate_id={b['id']}"
        self.assertEqual(
            self.client.get(path, headers={"Origin": "https://example.com"}).status_code, 403
        )
        self.assertEqual(
            self.client.get(path, headers={"Origin": self.settings.origin}).status_code, 200
        )
        with patch("codetrace_backend.reviews.MAX_RESPONSE_BYTES", 100):
            response = self.client.get(path, headers={"Origin": self.settings.origin})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["error"]["code"], "RESPONSE_TOO_LARGE")

    def test_different_pinned_dataset_version_is_rejected_without_reading_bundle(self):
        a, b = self.run_case(), self.run_case()
        manifest = copy.deepcopy(b["dataset"])
        manifest.update(sha256="d" * 64, version=2)
        report = copy.deepcopy(b["result"])
        report["dataset"] = {key: value for key, value in manifest.items() if key != "cases"}
        with self.store.database.connection() as connection:
            connection.execute(
                "INSERT INTO evaluation_datasets VALUES (?,?,?,?,?)",
                (
                    manifest["sha256"],
                    manifest["id"],
                    manifest["version"],
                    json.dumps(manifest),
                    b["created_at"],
                ),
            )
            connection.execute(
                "UPDATE evaluation_jobs SET dataset_sha256=?,result_json=? WHERE id=?",
                (manifest["sha256"], json.dumps(report), b["id"]),
            )
        response = self.comparison(a, b)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "EVALUATION_COMPARISON_INPUT_MISMATCH")

    def test_duplicate_finding_ids_cannot_be_compared_as_independent_evidence(self):
        a = self.process(self.submit(case_ids=["two-handlers"]))
        b = self.process(self.submit(case_ids=["two-handlers"]))
        report = copy.deepcopy(b["result"])
        findings = report["cases"][0]["findings"]
        self.assertEqual(len(findings), 2)
        findings[1]["id"] = findings[0]["id"]
        self.write_report(b, report)
        response = self.comparison(a, b)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "EVALUATION_COMPARISON_UNAVAILABLE")

    def coherent_write(self, baseline, candidate, sql_prefix, mutation):
        issued = threading.Event()
        original = self.store.database.connection
        owner = threading.get_ident()

        @contextmanager
        def connections(*args, **kwargs):
            with original(*args, **kwargs) as connection:
                if threading.get_ident() != owner:
                    connection.set_trace_callback(
                        lambda sql: issued.set() if sql.startswith(sql_prefix) else None
                    )
                yield connection

        read = self.store.read
        reads = []
        executor = self.enterContext(ThreadPoolExecutor(max_workers=1))
        future = None

        def interleave(connection, identifier):
            nonlocal future
            if threading.get_ident() != owner:
                return read(connection, identifier)
            value = read(connection, identifier)
            reads.append(id(connection))
            if len(reads) == 1:
                future = executor.submit(mutation)
                self.assertTrue(issued.wait(3), "Concurrent mutation did not reach its SQL write")
            return value

        with (
            patch.object(self.store.database, "connection", connections),
            patch.object(self.store, "read", interleave),
        ):
            report = EvaluationComparisonService(self.store).compare(
                baseline["id"], candidate["id"]
            )
        future.result(timeout=5)
        self.assertEqual(len(set(reads)), 1)
        return report

    def test_one_snapshot_survives_concurrent_evaluation_deletion(self):
        a, b = self.run_case(), self.run_case()
        report = self.coherent_write(
            a, b, "DELETE FROM evaluation_jobs", lambda: self.store.delete(b["id"])
        )
        self.assertEqual(report["candidate"]["id"], b["id"])
        self.assertEqual(self.comparison(a, b).status_code, 404)

    def test_one_snapshot_survives_concurrent_judgment_edit_and_next_read_observes_it(self):
        from codetrace_backend.evaluation.judgments import EvaluationJudgments

        a, b = self.model_pair()
        finding = a["result"]["cases"][0]["findings"][0]
        self.judge(a, [dict(finding_id=finding["id"], verdict="false_positive")])
        report = self.coherent_write(
            a,
            b,
            "INSERT INTO evaluation_judgments",
            lambda: EvaluationJudgments(self.store).save(b["id"], "new-bare-handler", 0, []),
        )
        self.assertFalse(report["quality_comparable"])
        self.assertIsNone(report["cases"][0]["candidate"]["judgment_revision"])
        after = self.comparison(a, b).json()
        self.assertTrue(after["quality_comparable"])
        self.assertEqual(after["cases"][0]["candidate"]["judgment_revision"], 1)


class EvaluationComparisonCliTests(unittest.TestCase):
    setUp = test_cli.CliIntegrationTests.setUp
    cli = test_cli.CliIntegrationTests.cli
    start_server = test_cli.CliIntegrationTests.start_server

    def test_real_cli_compare_export_restart_and_deleted_report(self):
        process, _ = self.start_server()
        jobs = []
        for _ in range(2):
            response = self.cli(
                "evaluations", extra=("start", "python-review-v1", "--case", "new-bare-handler")
            )
            self.assertEqual(response.returncode, 0, response.stderr)
            identifier = json.loads(response.stdout)["id"]
            self.assertEqual(
                self.cli("evaluations", extra=("wait", identifier, "--timeout", "30")).returncode, 0
            )
            jobs.append(identifier)
        output = self.root / "comparison.json"
        result = self.cli("evaluations", extra=("compare", *jobs, "--output", str(output)))
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report, json.loads(output.read_text()))
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertTrue(report["quality_comparable"])
        self.assertNotEqual(
            self.cli("evaluations", extra=("compare", *jobs, "--output", str(output))).returncode, 0
        )
        self.cli("stop")
        process.wait(5)
        self.start_server()
        self.assertEqual(self.cli("evaluations", extra=("compare", *jobs)).returncode, 0)
        self.cli("evaluations", extra=("delete", jobs[1], "--yes"))
        missing = self.cli("evaluations", extra=("compare", *jobs))
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("EVALUATION_NOT_FOUND", missing.stderr)
