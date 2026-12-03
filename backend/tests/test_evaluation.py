import copy
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from codetrace_backend.errors import ServiceError
from codetrace_backend.evaluation.cli import encode_report, write_report
from codetrace_backend.evaluation.datasets import EvaluationDataset, dataset_summary, load_dataset
from codetrace_backend.evaluation.runner import run_dataset
from codetrace_backend.evaluation.scoring import aggregate, score_case


def first_case():
    return load_dataset("python-review-v1")[0].cases[0]


def snapshot(case=None):
    case = case or first_case()
    return {
        "files": [
            {
                "path": file.path,
                "after": file.after or "",
                "skip_reason": None,
                "added_lines": list(range(1, len((file.after or "").splitlines()) + 1)),
            }
            for file in case.files
        ]
    }


def finding(**changes):
    return {
        "id": "finding-1",
        "rule_id": "PY001",
        "rule_version": 1,
        "path": "sample.py",
        "side": "after",
        "line_start": 3,
        "line_end": 4,
    } | changes


class DatasetTests(unittest.TestCase):
    def test_bundled_identity_splits_and_draft_labels_have_stable_digest(self):
        dataset, digest = load_dataset("python-review-v1")
        raw = (
            files("codetrace_backend.evaluation")
            .joinpath("fixtures", "python-review-v1.json")
            .read_bytes()
        )
        self.assertEqual(digest, hashlib.sha256(raw).hexdigest())
        summary = dataset_summary(dataset, digest, include_cases=True)
        self.assertEqual(summary["case_count"], 24)
        self.assertEqual(summary["splits"], {"development": 16, "held_out": 8})
        self.assertEqual(summary["known_issues"], 15)
        self.assertFalse(summary["independently_reviewed"])
        self.assertEqual(summary["label_status"], "draft")
        self.assertNotIn('"before":', json.dumps(summary))
        self.assertNotIn('"after":', json.dumps(summary))
        self.assertTrue(
            any(issue.rule_id is None for case in dataset.cases for issue in case.issues)
        )

    def test_unknown_dataset_cannot_be_a_filesystem_path(self):
        with patch("codetrace_backend.evaluation.datasets.files") as resource:
            for identifier in ("../../access.token", "/tmp/fixture", "python-review-v2"):
                with self.assertRaises(ServiceError) as failure:
                    load_dataset(identifier)
                self.assertEqual(failure.exception.code, "EVALUATION_DATASET_NOT_FOUND")
            resource.assert_not_called()

    def test_corrupt_oversized_and_wrong_identity_resources_fail_without_echoing_content(self):
        dataset, _ = load_dataset("python-review-v1")
        wrong = dataset.model_dump()
        wrong["id"] = "another-dataset"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "fixtures").mkdir()
            for raw in (
                b"private source is not valid JSON",
                b"x" * (1024 * 1024 + 1),
                json.dumps(wrong).encode(),
            ):
                (root / "fixtures" / "python-review-v1.json").write_bytes(raw)
                with (
                    patch("codetrace_backend.evaluation.datasets.files", return_value=root),
                    self.assertRaises(ServiceError) as failure,
                ):
                    load_dataset("python-review-v1")
                self.assertEqual(failure.exception.code, "EVALUATION_DATASET_INVALID")
                self.assertNotIn("private source", failure.exception.message)

    def test_dataset_rejects_duplicate_ids_paths_and_inconsistent_labels(self):
        base = load_dataset("python-review-v1")[0].model_dump()
        mutations = []
        duplicate = copy.deepcopy(base)
        duplicate["cases"].append(duplicate["cases"][0])
        mutations.append(duplicate)
        for field, value in (("label", "clean"), ("issues", []), ("extra", "ignored?")):
            broken = copy.deepcopy(base)
            broken["cases"][0][field] = value
            mutations.append(broken)
        duplicate = copy.deepcopy(base)
        duplicate["cases"][0]["files"] *= 2
        mutations.append(duplicate)
        for value in mutations:
            with self.subTest(value=value["cases"][0]["id"]), self.assertRaises(ValidationError):
                EvaluationDataset.model_validate(value)

    def test_paths_content_limits_and_evidence_anchors_are_validated_before_materialization(self):
        base = load_dataset("python-review-v1")[0].model_dump()
        for path in (
            "../outside.py",
            "/tmp/out.py",
            "a/../out.py",
            "a//b.py",
            ".git/config.py",
            "a\\b.py",
            "C:/out.py",
            "a\nb.py",
        ):
            broken = copy.deepcopy(base)
            broken["cases"][0]["files"][0]["path"] = path
            with self.subTest(path=path), self.assertRaises(ValidationError):
                EvaluationDataset.model_validate(broken)
        for changes in (
            {"line_end": 9999},
            {"line_start": 4, "line_end": 3},
            {"path": "missing.py"},
            {"rule_id": None},
            {"line_start": "3"},
        ):
            broken = copy.deepcopy(base)
            broken["cases"][0]["issues"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                EvaluationDataset.model_validate(broken)
        broken = copy.deepcopy(base)
        broken["cases"][0]["files"][0]["after"] = "é" * 32769
        with self.assertRaises(ValidationError):
            EvaluationDataset.model_validate(broken)


class ScoringTests(unittest.TestCase):
    def test_exact_match_credits_one_issue_and_duplicate_is_false_positive(self):
        value = score_case(first_case(), [finding(id="second"), finding(id="first")], snapshot())
        self.assertEqual(
            (value["true_positives"], value["false_positives"], value["false_negatives"]), (1, 1, 0)
        )
        self.assertEqual(value["matched"], [{"issue_id": "issue-1", "finding_id": "first"}])

    def test_partial_ranges_and_generic_model_rule_receive_no_credit(self):
        value = score_case(first_case(), [finding(line_end=3)], snapshot())
        self.assertEqual(value["partial_finding_ids"], ["finding-1"])
        self.assertEqual(
            (value["true_positives"], value["false_positives"], value["false_negatives"]), (0, 1, 1)
        )
        value = score_case(first_case(), [finding(rule_id="LLM001")], snapshot())
        self.assertEqual(value["true_positives"], 0)
        self.assertEqual(value["false_negatives"], 1)

    def test_invalid_locations_cannot_match_even_with_a_matching_rule(self):
        for changes in (
            {"path": "../sample.py"},
            {"side": "before"},
            {"line_start": 0},
            {"line_end": 9999},
            {"line_start": "3"},
        ):
            score = score_case(first_case(), [finding(**changes)], snapshot())
            with self.subTest(changes=changes):
                self.assertEqual(score["valid_locations"], 0)
                self.assertEqual(score["invalid_location_ids"], ["finding-1"])
                self.assertEqual(score["true_positives"], 0)
        value = snapshot()
        value["files"][0]["added_lines"] = []
        self.assertEqual(score_case(first_case(), [finding()], value)["valid_locations"], 0)

    def test_unsupported_issue_remains_a_miss_and_ambiguous_findings_stay_unscored(self):
        dataset, _ = load_dataset("python-review-v1")
        unsupported = next(case for case in dataset.cases if case.id == "inclusive-boundary")
        value = score_case(
            unsupported,
            [finding(path="bounds.py", line_start=2, line_end=2)],
            snapshot(unsupported),
        )
        self.assertEqual(value["false_negatives"], 1)
        self.assertEqual(value["false_positives"], 1)
        ambiguous = next(case for case in dataset.cases if case.id == "ambiguous-recovery")
        value = score_case(ambiguous, [finding(path="recovery.py")], snapshot(ambiguous))
        self.assertEqual(
            (value["true_positives"], value["false_positives"], value["false_negatives"]), (0, 0, 0)
        )
        self.assertEqual(value["unscored_findings"], 1)
        self.assertFalse(value["scored"])

    def test_zero_denominators_are_null_and_failures_do_not_erase_known_issues(self):
        metrics = aggregate([])
        for key in (
            "precision",
            "recall",
            "location_validity",
            "failure_rate",
            "completion_rate",
            "false_positives_per_clean_change",
            "mean_duration_ms",
            "p95_duration_ms",
        ):
            self.assertIsNone(metrics[key])
        outcomes = [
            {
                "label": "issue",
                "status": status,
                "duration_ms": 100,
                "checks_run": 0,
                "skipped": [],
                "score": score_case(first_case(), [], {"files": []}),
            }
            for status in ("failed", "not_run")
        ]
        metrics = aggregate(outcomes)
        self.assertEqual(metrics["known_issues"], 2)
        self.assertEqual(metrics["false_negatives"], 2)
        self.assertEqual(metrics["recall"], 0)
        self.assertEqual(metrics["failure_rate"], 1)
        self.assertEqual(metrics["completion_rate"], 0)


class EvaluationRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset, cls.digest = load_dataset("python-review-v1")
        with patch(
            "socket.socket", side_effect=AssertionError("Evaluation must not contact a service")
        ):
            cls.report = run_dataset(cls.dataset, cls.digest, "all")

    def test_actual_git_reader_and_rule_report_misses_false_positive_and_skips(self):
        report = self.report
        self.assertEqual(report["status"], "completed")
        metrics = report["metrics"]
        self.assertEqual(
            (metrics["cases"], metrics["completed_cases"], metrics["failed_cases"]), (24, 24, 0)
        )
        self.assertEqual(
            (metrics["true_positives"], metrics["false_positives"], metrics["false_negatives"]),
            (8, 1, 7),
        )
        self.assertEqual(metrics["unscored_findings"], 1)
        self.assertEqual(metrics["location_validity"], 1)
        self.assertGreater(metrics["skipped_files"], 0)
        self.assertEqual(report["provenance"]["status"], "not_evaluated")
        self.assertIsNone(report["provenance"]["coverage"])

    def test_actual_rename_deleted_binary_and_context_limited_cases_are_visible(self):
        cases = {case["id"]: case for case in self.report["cases"]}
        rename = cases["rename-only"]["files"]
        self.assertTrue(
            any(file["status"] == "R" and file["old_path"] == "old worker.py" for file in rename),
            rename,
        )
        for identifier in ("deleted-only", "binary-python", "context-limit", "invalid-syntax"):
            self.assertEqual(cases[identifier]["checks_run"], 0)
            self.assertTrue(cases[identifier]["skipped"])
        self.assertEqual(cases["context-limit"]["score"]["false_negatives"], 1)

    def test_report_excludes_source_private_paths_and_unreviewed_authorship_claims(self):
        encoded = encode_report(self.report)
        for text in (
            "fixture source must never execute",
            '"before":',
            '"after":',
            "access.token",
            tempfile.gettempdir(),
        ):
            self.assertNotIn(text, encoded)
        self.assertEqual(self.report["dataset"]["sha256"], self.digest)
        self.assertFalse(self.report["dataset"]["independently_reviewed"])
        self.assertTrue(
            all(
                finding["source_attribution"] == "unknown"
                for case in self.report["cases"]
                for finding in case["findings"]
            )
        )

    def test_default_split_does_not_run_held_out_cases_and_synthetic_repositories_are_removed(self):
        dataset = self.dataset.model_copy(
            update={"cases": [self.dataset.cases[0], self.dataset.cases[-1]]}
        )
        from codetrace_backend.evaluation.runner import collect_case

        roots = []

        def collected(case, root, check):
            roots.append(root)
            return collect_case(case, root, check)

        with patch("codetrace_backend.evaluation.runner.collect_case", side_effect=collected):
            report = run_dataset(dataset, self.digest)
        self.assertEqual([case["id"] for case in report["cases"]], ["new-bare-handler"])
        self.assertTrue(roots)
        self.assertTrue(all(not root.exists() for root in roots))

    def test_cancellation_and_timeout_preserve_misses_for_unfinished_cases(self):
        cancel = threading.Event()
        cancel.set()
        report = run_dataset(self.dataset, self.digest, "all", cancel=cancel)
        self.assertEqual(report["status"], "cancelled")
        self.assertEqual(report["metrics"]["not_run_cases"], 23)
        self.assertEqual(report["metrics"]["false_negatives"], 15)
        with patch(
            "codetrace_backend.evaluation.runner.collect_case",
            side_effect=ServiceError("EVALUATION_TIMEOUT", "sensitive internal text"),
        ):
            report = run_dataset(self.dataset, self.digest, "all")
        self.assertEqual(report["status"], "timed_out")
        self.assertEqual(report["metrics"]["failed_cases"], 1)
        self.assertEqual(report["metrics"]["not_run_cases"], 23)
        self.assertEqual(report["metrics"]["known_issues"], 15)
        self.assertNotIn("sensitive internal text", encode_report(report))

    def test_explicit_holdout_selection_invalid_options_and_empty_splits(self):
        report = run_dataset(self.dataset, self.digest, "held_out")
        self.assertEqual(report["metrics"]["cases"], 8)
        self.assertTrue(all(case["split"] == "held_out" for case in report["cases"]))
        for split, timeout in (("unknown", 60), ("all", 0), ("all", 301), ("all", True)):
            with self.subTest(split=split, timeout=timeout), self.assertRaises(ServiceError):
                run_dataset(self.dataset, self.digest, split, timeout_seconds=timeout)
        development = self.dataset.model_copy(update={"cases": [self.dataset.cases[0]]})
        with self.assertRaises(ServiceError) as failure:
            run_dataset(development, self.digest, "held_out")
        self.assertEqual(failure.exception.code, "EVALUATION_SPLIT_EMPTY")

    def test_unexpected_case_failure_is_safe_and_next_case_can_complete(self):
        from codetrace_backend.evaluation.runner import collect_case

        dataset = self.dataset.model_copy(update={"cases": self.dataset.cases[:2]})
        calls = 0

        def collected(case, root, check):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("secret source or implementation traceback")
            return collect_case(case, root, check)

        with patch("codetrace_backend.evaluation.runner.collect_case", side_effect=collected):
            report = run_dataset(dataset, self.digest)
        self.assertEqual(report["status"], "completed_with_errors")
        self.assertEqual(report["cases"][0]["error_code"], "EVALUATION_CASE_FAILED")
        self.assertEqual(report["cases"][1]["status"], "completed")
        self.assertEqual(report["metrics"]["known_issues"], 1)
        self.assertNotIn("secret source", encode_report(report))

    def test_cleanup_failure_discards_partial_findings_and_preserves_the_miss(self):
        temporary_directory = tempfile.TemporaryDirectory

        @contextmanager
        def cleanup_failure(*args, **kwargs):
            with temporary_directory(*args, **kwargs) as directory:
                yield directory
            raise OSError("private cleanup detail")

        dataset = self.dataset.model_copy(update={"cases": [self.dataset.cases[0]]})
        with patch(
            "codetrace_backend.evaluation.runner.tempfile.TemporaryDirectory", cleanup_failure
        ):
            report = run_dataset(dataset, self.digest)
        self.assertEqual(report["status"], "completed_with_errors")
        self.assertEqual(report["cases"][0]["findings"], [])
        self.assertEqual(report["metrics"]["true_positives"], 0)
        self.assertEqual(report["metrics"]["false_negatives"], 1)
        self.assertNotIn("private cleanup detail", encode_report(report))


class EvaluationCliTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(
            self.enterContext(tempfile.TemporaryDirectory(prefix="codetrace-evaluation-cli-"))
        )

    def cli(self, *arguments):
        environment = dict(
            os.environ,
            CODETRACE_DATA_DIR=str(self.root / "unavailable-state"),
            CODETRACE_PORT="not-a-port",
        )
        return subprocess.run(
            [sys.executable, "-m", "codetrace_backend", "evaluations", *arguments],
            env=environment,
            capture_output=True,
            text=True,
            timeout=20,
        )

    def test_dataset_listing_and_inspection_work_without_service_token_or_state(self):
        listing = self.cli("datasets")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertEqual(json.loads(listing.stdout)["datasets"][0]["case_count"], 24)
        shown = self.cli("dataset", "python-review-v1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(len(json.loads(shown.stdout)["cases"]), 24)
        self.assertFalse((self.root / "unavailable-state").exists())

    def test_default_offline_run_exports_a_private_report_and_refuses_overwrite_or_symlink(self):
        output = self.root / "evaluation-results.json"
        run = self.cli("run", "python-review-v1", "--output", str(output))
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report, json.loads(output.read_text()))
        self.assertEqual(report["split"], "development")
        self.assertEqual(report["metrics"]["cases"], 16)
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
        self.assertFalse((self.root / "unavailable-state").exists())
        before = output.read_bytes()
        repeated = self.cli("run", "python-review-v1", "--output", str(output))
        self.assertEqual(repeated.returncode, 1)
        self.assertIn("EVALUATION_OUTPUT_EXISTS", repeated.stderr)
        alias = self.root / "alias.json"
        alias.symlink_to(output)
        refused = self.cli("run", "python-review-v1", "--output", str(alias))
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(output.read_bytes(), before)

    def test_report_bounds_and_exclusive_creation_are_enforced(self):
        with self.assertRaises(ServiceError) as failure:
            encode_report({"oversized": "x" * (4 * 1024 * 1024)})
        self.assertEqual(failure.exception.code, "EVALUATION_REPORT_TOO_LARGE")
        path = self.root / "report.json"
        write_report(path, "{}\n")
        with self.assertRaises(ServiceError):
            write_report(path, "changed")
        self.assertEqual(path.read_text(), "{}\n")

    def test_incomplete_run_exits_two_but_score_misses_are_not_execution_errors(self):
        from io import StringIO

        from codetrace_backend.cli import main

        with (
            patch("sys.argv", ["codetrace-server", "evaluations", "run", "python-review-v1"]),
            patch(
                "codetrace_backend.cli.connect",
                side_effect=AssertionError("Offline command connected"),
            ),
            patch(
                "codetrace_backend.evaluation.cli.run_dataset", return_value={"status": "timed_out"}
            ),
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            with self.assertRaises(SystemExit) as stopped:
                main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertEqual(json.loads(output.getvalue())["status"], "timed_out")
