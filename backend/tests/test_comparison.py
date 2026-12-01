import json
import sqlite3
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from uuid import uuid4

import test_cli
import test_reviews
from repo_fixtures import git, make_repository

from codetrace_backend.comparison import ComparisonService, ReviewComparison, compare
from codetrace_backend.jobs_store import fingerprint
from codetrace_backend.schemas import Finding, ReviewJob, ReviewResult
from codetrace_backend.storage import now


def finding(**changes):
    value = dict(
        id=uuid4(),
        fingerprint="f" * 64,
        snapshot_hash="a" * 64,
        title="Potential issue",
        description="Candidate only",
        path="sample.py",
        line_start=4,
        line_end=5,
        evidence="Historical metadata",
        suggested_action="Inspect",
    )
    value.update(changes)
    return Finding(**value)


def run(findings=(), **changes):
    result = ReviewResult(
        summary="Fixture",
        files_considered=1,
        files_analyzed=1,
        checks_run=1,
        skipped=[],
        limitations=[],
        findings=list(findings),
        stale_at_completion=False,
    )
    value = dict(
        id=uuid4(),
        repository_id="11111111-1111-4111-8111-111111111111",
        status="completed",
        stage=None,
        scope="unstaged",
        paths=[],
        snapshot_hash="a" * 64,
        base_ref=None,
        limits={},
        exclusions=[],
        retry_of=None,
        cancel_requested=False,
        created_at=now(),
        started_at=None,
        finished_at=now(),
        error_code=None,
        error_message=None,
        result=result,
    )
    value.update(changes)
    return ReviewJob(**value)


class ComparisonMatchingTests(unittest.TestCase):
    def test_snapshot_fingerprints_ids_and_explanatory_text_are_not_cross_run_identity(self):
        old = finding()
        new = finding(
            fingerprint="e" * 64,
            snapshot_hash="b" * 64,
            description="Different explanation",
            evidence="Different evidence",
            suggested_action="Different suggestion",
            title="  POTENTIAL\tissue ",
        )
        left, right = run([old]), run([new], snapshot_hash="b" * 64)
        right.result.provider, right.result.model = "fixture", "supplied-model"
        value = ReviewComparison.model_validate(compare(left, right))
        self.assertEqual(value.counts.persisting, 1)
        self.assertEqual(value.counts.added + value.counts.resolved, 0)
        self.assertEqual(value.groups[0].baseline_finding_ids, [old.id])
        self.assertEqual(value.groups[0].candidate_finding_ids, [new.id])
        self.assertEqual(value.input_differences, ["snapshot_hash"])
        self.assertEqual(value.configuration_differences, ["result.provider", "result.model"])
        self.assertEqual(value.candidate.result.findings[0].title, new.title)

    def test_changed_locations_titles_rules_categories_and_severity_do_not_fuzzy_match(self):
        for changes in (
            dict(line_start=5, line_end=6),
            dict(path="renamed.py"),
            dict(title="Other issue"),
            dict(rule_id="LLM001"),
            dict(category="security"),
            dict(severity="info"),
        ):
            with self.subTest(changes=changes):
                value = compare(run([finding()]), run([finding(**changes)]))
                self.assertEqual(
                    value["counts"],
                    dict(
                        baseline_findings=1,
                        candidate_findings=1,
                        added=1,
                        resolved=1,
                        persisting=0,
                        ambiguous=0,
                    ),
                )

    def test_duplicate_keys_remain_one_ambiguous_group_without_arbitrary_pairs(self):
        a, b, c = finding(), finding(title="potential  ISSUE"), finding()
        left, right = run([a, b]), run([c])
        value = compare(left, right)
        self.assertEqual(value["counts"]["ambiguous"], 1)
        self.assertEqual(value["counts"]["persisting"], 0)
        self.assertEqual(set(value["groups"][0]["baseline_finding_ids"]), {a.id, b.id})
        left.result.findings.reverse()
        self.assertEqual(compare(left, right)["groups"], value["groups"])
        one_sided = compare(left, run())
        self.assertEqual(one_sided["counts"]["ambiguous"], 1)
        self.assertEqual(one_sided["counts"]["resolved"], 0)

    def test_empty_skipped_unknown_freshness_and_configuration_are_disclosed_without_scores(self):
        left, right = (
            run(),
            run(
                scope="staged",
                paths=["chosen.py"],
                base_ref="other",
                limits={"max_files": 1},
                exclusions=["generated/*"],
            ),
        )
        right.context.mode = "related"
        right.result.files_analyzed, right.result.checks_run = 0, 0
        right.result.stale_at_completion = None
        right.result.context_stale_at_completion = True
        value = ReviewComparison.model_validate(compare(left, right)).model_dump(mode="json")
        self.assertTrue(value["candidate_only"])
        self.assertEqual(value["groups"], [])
        self.assertEqual(
            value["input_differences"], ["scope", "paths", "base_ref", "limits", "exclusions"]
        )
        self.assertEqual(value["configuration_differences"], ["request.context"])
        self.assertIn("incomplete file coverage", " ".join(value["warnings"]))
        self.assertIn("unknown freshness", " ".join(value["warnings"]))
        for key in ("precision", "recall", "quality_score", "authorship_percentage"):
            self.assertNotIn(key, value)


class ComparisonApiTests(unittest.TestCase):
    setUp = test_reviews.ReviewApiTests.setUp
    submit = test_reviews.ReviewApiTests.submit
    process = test_reviews.ReviewApiTests.process
    get = test_reviews.ReviewApiTests.get

    def completed(self, **kwargs):
        job = self.submit(**kwargs)
        self.process()
        return self.get(job["id"])

    def comparison(self, left, right):
        return self.client.get(
            "/api/v1/reviews/compare", params=dict(baseline_id=left["id"], candidate_id=right["id"])
        )

    def test_identical_location_across_changed_snapshot_persists_without_mutating_history(self):
        left = self.completed()
        (self.repo / "sample.py").write_text(test_reviews.SOURCE + "\nvalue = 2\n")
        right = self.completed()
        before = self.settings.database_file.read_bytes()
        value = self.comparison(left, right)
        self.assertEqual(value.status_code, 200, value.text)
        data = value.json()
        self.assertNotEqual(
            left["result"]["findings"][0]["fingerprint"],
            right["result"]["findings"][0]["fingerprint"],
        )
        self.assertEqual(data["counts"]["persisting"], 1)
        self.assertEqual(data["baseline"], left)
        self.assertEqual(data["candidate"], right)
        self.assertEqual(data["input_differences"], ["snapshot_hash"])
        self.assertEqual(self.settings.database_file.read_bytes(), before)
        self.assertEqual(self.get(left["id"]), left)
        self.assertEqual(self.get(right["id"]), right)
        self.assertNotIn(test_reviews.TOKEN, value.text)

    def test_resolved_added_and_moved_line_candidates_have_disclosed_snapshot_differences(self):
        left = self.completed()
        (self.repo / "sample.py").write_text("# shifted\n" + test_reviews.SOURCE)
        shifted = self.completed()
        counts = self.comparison(left, shifted).json()["counts"]
        self.assertEqual((counts["added"], counts["resolved"], counts["persisting"]), (1, 1, 0))
        (self.repo / "sample.py").write_text("value = 2\n")
        fixed = self.completed()
        self.assertEqual(self.comparison(left, fixed).json()["counts"]["resolved"], 1)
        self.assertEqual(self.comparison(fixed, left).json()["counts"]["added"], 1)
        staged = self.completed(scope="staged")
        response = self.comparison(staged, left).json()
        self.assertIn("scope", response["input_differences"])
        self.assertEqual(response["counts"]["added"], 1)

    def test_same_run_pending_terminal_missing_and_different_repositories_are_refused(self):
        left = self.completed()
        self.assertEqual(self.comparison(left, left).json()["error"]["code"], "COMPARISON_SAME_RUN")
        pending = self.submit()
        for status in ("queued", "running", "failed", "cancelled", "interrupted", "completed"):
            with self.worker.store.database.connection() as connection:
                connection.execute("UPDATE jobs SET status=? WHERE id=?", (status, pending["id"]))
            response = self.comparison(left, pending)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()["error"]["code"], "COMPARISON_NOT_COMPLETED")
        self.client.delete(f"/api/v1/jobs/{pending['id']}")
        self.assertEqual(self.comparison(left, pending).status_code, 404)
        other_root = make_repository(self.root / "other")
        other = self.client.post(
            "/api/v1/repositories", json=dict(root=str(other_root), trusted=True)
        ).json()
        other_job = self.client.post("/api/v1/reviews", json=dict(repository_id=other["id"])).json()
        self.process()
        response = self.comparison(left, other_job)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "COMPARISON_REPOSITORY_MISMATCH")

    def test_read_authentication_query_validation_and_cookie_origin(self):
        left, right = self.completed(), self.completed()
        for query in ({}, dict(baseline_id="invalid", candidate_id=right["id"])):
            self.assertEqual(
                self.client.get("/api/v1/reviews/compare", params=query).status_code, 422
            )
        self.client.headers.clear()
        self.assertEqual(self.comparison(left, right).status_code, 401)
        self.client.post(
            "/api/v1/session",
            headers={"Origin": self.settings.origin},
            json=dict(token=test_reviews.TOKEN),
        )
        self.client.headers["Origin"] = self.settings.origin
        self.assertEqual(self.comparison(left, right).status_code, 200)
        self.assertEqual(
            self.client.get(
                "/api/v1/reviews/compare",
                params=dict(baseline_id=left["id"], candidate_id=right["id"]),
                headers={"Origin": "https://evil.test"},
            ).status_code,
            403,
        )

    def test_historical_comparison_survives_missing_source_and_deletion_invalidates_future_reads(
        self,
    ):
        from unittest.mock import patch

        left, right = self.completed(), self.completed()
        self.repo.rename(self.root / "unavailable-repository")
        with (
            patch.object(
                self.worker.repositories, "snapshot", side_effect=AssertionError("No source read")
            ),
            patch("codetrace_backend.reviews.provider_for", side_effect=AssertionError("No model")),
        ):
            self.assertEqual(self.comparison(left, right).status_code, 200)
        self.client.delete(f"/api/v1/jobs/{right['id']}")
        self.assertEqual(self.comparison(left, right).status_code, 404)
        self.assertEqual(self.get(left["id"]), left)

    def test_result_bounds_corruption_hash_mismatch_and_response_size_fail_without_partial_data(
        self,
    ):
        from unittest.mock import patch

        left, right = self.completed(), self.completed()
        database = self.worker.store.database
        with database.connection() as connection:
            original = connection.execute(
                "SELECT result_json FROM jobs WHERE id=?", (right["id"],)
            ).fetchone()[0]
            connection.execute(
                "UPDATE jobs SET result_json=? WHERE id=?", ("private invalid json", right["id"])
            )
        response = self.comparison(left, right)
        self.assertEqual(response.json()["error"]["code"], "COMPARISON_UNAVAILABLE")
        self.assertNotIn("private invalid", response.text)
        with database.connection() as connection:
            connection.execute("UPDATE jobs SET result_json=? WHERE id=?", (original, right["id"]))
            for index in range(100):
                item = {
                    **right["result"]["findings"][0],
                    "id": str(uuid4()),
                    "fingerprint": fingerprint(["bounded fixture", index]),
                }
                connection.execute(
                    "INSERT INTO findings VALUES (?,?,?,?)",
                    (item["id"], right["id"], item["fingerprint"], json.dumps(item)),
                )
        self.assertEqual(self.comparison(left, right).json()["error"]["code"], "COMPARISON_LIMIT")
        with database.connection() as connection:
            connection.execute(
                "DELETE FROM findings WHERE job_id=? AND id!=?",
                (right["id"], right["result"]["findings"][0]["id"]),
            )
            item = {**right["result"]["findings"][0], "snapshot_hash": "0" * 64}
            connection.execute(
                "UPDATE findings SET payload_json=? WHERE id=?", (json.dumps(item), item["id"])
            )
        self.assertEqual(
            self.comparison(left, right).json()["error"]["code"], "COMPARISON_UNAVAILABLE"
        )
        with database.connection() as connection:
            connection.execute(
                "UPDATE findings SET payload_json=? WHERE id=?",
                (json.dumps(right["result"]["findings"][0]), item["id"]),
            )
        with patch("codetrace_backend.reviews.MAX_RESPONSE_BYTES", 128):
            response = self.comparison(left, right)
        self.assertEqual(response.status_code, 413)
        self.assertNotIn("baseline", response.json())

    def test_two_runs_are_read_in_one_transaction_during_history_deletion(self):
        from unittest.mock import patch

        left, right = self.completed(), self.completed()
        database = self.worker.store.database
        original = database.connection
        deleted, future = threading.Event(), []

        def remove():
            connection = sqlite3.connect(database.path, timeout=5)
            try:
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("DELETE FROM jobs WHERE id=?", (right["id"],))
                deleted.set()
                connection.commit()
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=1) as pool:

            class Proxy:
                def __init__(self, connection):
                    self.connection = connection

                def execute(self, query, parameters=()):
                    cursor = self.connection.execute(query, parameters)
                    if query.startswith("SELECT payload_json") and not future:
                        future.append(pool.submit(remove))
                        self_test.assertTrue(deleted.wait(2))
                    return cursor

            self_test = self

            @contextmanager
            def wrapped():
                with original() as connection:
                    yield Proxy(connection)

            with patch.object(database, "connection", wrapped):
                value = ComparisonService(database).compare(left["id"], right["id"])
            future[0].result(5)
        self.assertEqual(str(value["candidate"].id), right["id"])
        self.assertEqual(value["counts"]["persisting"], 1)
        self.assertEqual(self.comparison(left, right).status_code, 404)


class ComparisonCliTests(unittest.TestCase):
    setUp = test_cli.CliIntegrationTests.setUp
    cli = test_cli.CliIntegrationTests.cli
    start_server = test_cli.CliIntegrationTests.start_server

    def test_actual_cli_model_free_comparison_restart_and_safe_deletion_errors(self):
        process, _ = self.start_server()
        repo = make_repository(self.root / "compare repo")
        source = repo / "sample.py"
        source.write_text(test_reviews.SOURCE)
        registered = json.loads(
            self.cli("repositories", extra=("register", str(repo), "--trust")).stdout
        )

        def completed():
            submitted = self.cli("reviews", extra=("start", registered["id"]))
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            waited = self.cli(
                "jobs", extra=("wait", json.loads(submitted.stdout)["id"], "--timeout", "5")
            )
            self.assertEqual(waited.returncode, 0, waited.stderr)
            return json.loads(waited.stdout)

        left = completed()
        source.write_text("value = 2\n")
        right = completed()
        compared = self.cli("jobs", extra=("compare", left["id"], right["id"]))
        self.assertEqual(compared.returncode, 0, compared.stderr)
        data = json.loads(compared.stdout)
        self.assertEqual(data["counts"]["resolved"], 1)
        self.assertTrue(data["candidate_only"])
        self.assertEqual(source.read_text(), "value = 2\n")
        self.assertEqual(git(repo, "show", ":sample.py"), b"value = 1\n")
        self.assertEqual(self.cli("stop").returncode, 0)
        process.wait(5)
        self.start_server()
        replay = json.loads(self.cli("jobs", extra=("compare", left["id"], right["id"])).stdout)
        self.assertEqual(replay["groups"], data["groups"])
        same = self.cli("jobs", extra=("compare", left["id"], left["id"]))
        self.assertEqual(same.returncode, 1)
        self.assertIn("COMPARISON_SAME_RUN", same.stderr)
        self.cli("jobs", extra=("delete", right["id"], "--yes"))
        absent = self.cli("jobs", extra=("compare", left["id"], right["id"]))
        self.assertEqual(absent.returncode, 1)
        self.assertIn("JOB_NOT_FOUND", absent.stderr)
