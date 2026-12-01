import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_cli
import test_reviews
from repo_fixtures import git

from codetrace_backend.auth import COOKIE_NAME
from codetrace_backend.indexing import extractor
from codetrace_backend.review_rules import checkpoint

SOURCE = "import os as operating\nfrom .helpers import run\n\n@decorate()\nclass Worker:\n    def execute(self, value=default()):\n        def nested():\n            return run()\n        return nested()\n"


class ExtractorTests(unittest.TestCase):
    def test_scope_decorated_ranges_imports_and_candidate_calls_without_execution(self):
        value = extractor.extract(SOURCE, "sample.py", "a" * 64, len(SOURCE), lambda: None)
        self.assertEqual(value["status"], "indexed")
        self.assertEqual(
            [
                (s["qualified_name"], s["line_start"], s["definition_line"], s["line_end"])
                for s in value["symbols"]
            ],
            [("Worker", 4, 5, 9), ("Worker.execute", 6, 6, 9), ("Worker.execute.nested", 7, 7, 8)],
        )
        self.assertEqual(value["imports"][0]["module"], "os")
        self.assertEqual(value["imports"][0]["alias"], "operating")
        self.assertEqual(value["imports"][1]["level"], 1)
        references = {(r["name"], r["scope"]) for r in value["references"]}
        self.assertEqual(
            references,
            {
                ("decorate", None),
                ("default", "Worker"),
                ("run", "Worker.execute.nested"),
                ("nested", "Worker.execute"),
            },
        )
        self.assertTrue(
            all(r["relationship"] == "syntactic_call_candidate" for r in value["references"])
        )
        self.assertNotIn("source", value)
        self.assertNotIn("return run()", json.dumps(value))

    def test_lambda_comprehensions_and_async_definitions_keep_container_scope(self):
        source = "factory = lambda: helper()\nasync def outer():\n    return [f(item) for item in source()]\n"
        result = extractor.extract(source, "sample.py", "a" * 64, len(source), lambda: None)
        self.assertEqual(result["symbols"][0]["kind"], "async_function")
        self.assertEqual(
            {(r["name"], r["scope"]) for r in result["references"]},
            {("helper", None), ("f", "outer"), ("source", "outer")},
        )

    def test_invalid_syntax_has_no_stale_symbols_and_explicit_limitation(self):
        result = extractor.extract("def broken(:\n", "bad.py", "b" * 64, 13, lambda: None)
        self.assertEqual(result["status"], "parse_error")
        self.assertEqual(result["symbols"], [])
        self.assertIn("Diff-only", result["limitations"][0])

    def test_extraction_bounds_and_cancellation_are_visible(self):
        with patch.object(extractor, "MAX_SYMBOLS", 1):
            value = extractor.extract(
                "def first(): pass\ndef second(): pass\n", "sample.py", "a" * 64, 36, lambda: None
            )
        self.assertEqual(value["symbols_count"], 1)
        self.assertIn("truncated", value["limitations"][0])
        cancel = threading.Event()
        cancel.set()
        from codetrace_backend.review_rules import ReviewCancelled

        with self.assertRaises(ReviewCancelled):
            extractor.extract("value=1", "sample.py", "a" * 64, 7, lambda: checkpoint(cancel))


class IndexApiTests(unittest.TestCase):
    setUp = test_reviews.ReviewApiTests.setUp

    @property
    def endpoint(self):
        return f"/api/v1/repositories/{self.repository['id']}/index"

    def submit(self, options=None, key=None):
        headers = {"Idempotency-Key": key} if key else {}
        response = self.client.post(self.endpoint, json=options or {}, headers=headers)
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()

    def process(self, job):
        self.client.portal.call(self.worker.process_one)
        return self.client.get(f"/api/v1/index-jobs/{job['id']}").json()

    def detail(self, path="sample.py"):
        return self.client.get(self.endpoint + "/file", params={"path": path})

    def test_initial_incremental_edit_delete_rename_and_metadata_only_persistence(self):
        (self.repo / "sample.py").write_text(SOURCE)
        (self.repo / "second.py").write_text("def helper():\n    return 123456789\n")
        git(self.repo, "add", "second.py")
        first = self.process(self.submit())
        self.assertEqual(first["status"], "completed", first)
        self.assertEqual(first["result"]["files_parsed"], 2)
        self.assertEqual(self.detail().json()["symbols"][1]["name"], "execute")
        with patch.object(extractor, "extract", wraps=extractor.extract) as parse:
            second = self.process(self.submit())
            self.assertEqual(second["result"]["files_reused"], 2)
            parse.assert_not_called()
            (self.repo / "second.py").write_text("def changed():\n    return 987654321\n")
            third = self.process(self.submit())
            self.assertEqual(third["result"]["files_parsed"], 1)
            self.assertEqual(third["result"]["files_reused"], 1)
            self.assertEqual(parse.call_count, 1)
        git(self.repo, "mv", "second.py", "renamed.py")
        renamed = self.process(self.submit())
        self.assertEqual(renamed["result"]["files_removed"], 1)
        self.assertEqual(self.detail("second.py").status_code, 404)
        self.assertEqual(self.detail("renamed.py").json()["symbols"][0]["name"], "changed")
        (self.repo / "renamed.py").unlink()
        deleted = self.process(self.submit())
        self.assertEqual(deleted["result"]["files_skipped"], 1)
        self.assertEqual(self.detail("renamed.py").json()["symbols"], [])
        with self.app.state.index_service.store.database.connection() as connection:
            text = "\n".join(connection.iterdump())
            self.assertNotIn("return 987654321", text)
            self.assertNotIn("return run()", text)
        self.assertEqual(git(self.repo, "show", ":sample.py"), b"value = 1\n")
        self.assertEqual((self.repo / "sample.py").read_text(), SOURCE)

    def test_untracked_is_explicit_exclusions_and_byte_file_limits_are_disclosed(self):
        (self.repo / "new.py").write_text("def new(): pass\n")
        (self.repo / "credentials.py").write_text("sensitive = 'never indexed'\n")
        git(self.repo, "add", "credentials.py")
        first = self.process(self.submit())
        self.assertEqual(first["result"]["files_stored"], 1)
        self.assertEqual(first["result"]["excluded_paths"], 1)
        self.assertEqual(self.detail("new.py").status_code, 404)
        explicit = self.process(self.submit({"untracked_paths": ["new.py"]}))
        self.assertEqual(explicit["result"]["files_stored"], 2)
        self.assertEqual(self.detail("new.py").json()["symbols"][0]["name"], "new")
        bounded = self.process(
            self.submit({"untracked_paths": ["new.py"], "limits": {"max_files": 1}})
        )
        self.assertTrue(bounded["result"]["partial"])
        self.assertEqual(bounded["result"]["files_omitted"], 1)
        (self.repo / "sample.py").write_text("x" * 1025)
        limited = self.process(self.submit({"limits": {"max_file_bytes": 1024}}))
        self.assertEqual(limited["result"]["files_skipped"], 1)
        self.assertIn("byte budget", self.detail().json()["limitations"][0])

    def test_invalid_python_binary_symlink_and_untracked_traversal(self):
        (self.repo / "sample.py").write_text("def broken(:\n")
        job = self.process(self.submit())
        self.assertEqual(job["result"]["parse_errors"], 1)
        self.assertEqual(self.detail().json()["status"], "parse_error")
        (self.repo / "sample.py").write_bytes(b"\0binary")
        self.assertEqual(self.process(self.submit())["result"]["files_skipped"], 1)
        (self.repo / "sample.py").unlink()
        (self.repo / "sample.py").symlink_to(self.root / "outside.py")
        (self.root / "outside.py").write_text("def outside(): pass\n")
        self.assertEqual(self.process(self.submit())["result"]["files_skipped"], 1)
        for path in ("../outside.py", "/tmp/x.py", ".git/config.py", "./sample.py"):
            self.assertEqual(
                self.client.post(self.endpoint, json={"untracked_paths": [path]}).status_code, 422
            )
        response = self.client.post(self.endpoint, json={"untracked_paths": ["missing.py"]})
        self.assertEqual(response.status_code, 409)

    def test_idempotency_busy_and_cancel_retry_preserve_options(self):
        options = {"limits": {"max_files": 3}}
        first = self.submit(options, "index-first-key")
        self.assertEqual(self.submit(options, "index-first-key")["id"], first["id"])
        self.assertEqual(self.client.post(self.endpoint, json={}).status_code, 409)
        self.assertEqual(
            self.client.post(
                self.endpoint, json={}, headers={"Idempotency-Key": "index-first-key"}
            ).status_code,
            409,
        )
        self.assertEqual(self.client.delete(self.endpoint).status_code, 409)
        cancelled = self.client.post(f"/api/v1/index-jobs/{first['id']}/cancel").json()
        self.assertEqual(cancelled["status"], "cancelled")
        retried = self.client.post(
            f"/api/v1/index-jobs/{first['id']}/retry",
            headers={"Idempotency-Key": "index-retry-key"},
        ).json()
        self.assertEqual(retried["options"], first["options"])
        self.assertEqual(retried["retry_of"], first["id"])
        self.assertEqual(self.process(retried)["status"], "completed")
        self.assertEqual(
            self.client.post(f"/api/v1/index-jobs/{retried['id']}/retry").status_code, 409
        )

    def test_failure_and_running_cancel_leave_previous_generation_intact(self):
        first = self.process(self.submit())
        prior = self.client.get(self.endpoint).json()["result"]
        original = extractor.extract

        def change(*args):
            value = original(*args)
            (self.repo / "sample.py").write_text("changed = 9\n")
            return value

        (self.repo / "sample.py").write_text("def new(): pass\n")
        with patch.object(extractor, "extract", side_effect=change):
            failed = self.process(self.submit())
        self.assertEqual(failed["error_code"], "INDEX_INPUTS_CHANGED")
        self.assertEqual(self.client.get(self.endpoint).json()["result"], prior)
        entered, release = threading.Event(), threading.Event()

        def slow(*args):
            entered.set()
            self.assertTrue(release.wait(3))
            return original(*args)

        job = self.submit()
        with patch.object(extractor, "extract", side_effect=slow):
            future = self.client.portal.start_task_soon(self.worker.process_one)
            try:
                self.assertTrue(entered.wait(2))
                self.client.post(f"/api/v1/index-jobs/{job['id']}/cancel")
            finally:
                release.set()
                future.result(3)
        self.assertEqual(
            self.client.get(f"/api/v1/index-jobs/{job['id']}").json()["status"], "cancelled"
        )
        self.assertEqual(
            self.client.get(self.endpoint).json()["result"]["generation_id"], first["id"]
        )

    def test_timeout_and_metadata_limit_keep_previous_generation(self):
        self.process(self.submit())
        prior = self.client.get(self.endpoint).json()["result"]
        with patch("codetrace_backend.indexing.builder.MAX_METADATA_BYTES", 1):
            failed = self.process(self.submit())
        self.assertEqual(failed["error_code"], "INDEX_LIMIT")
        with patch("codetrace_backend.indexing.builder.monotonic", side_effect=[0, 1000]):
            timed = self.process(self.submit())
        self.assertEqual(timed["error_code"], "INDEX_TIMEOUT")
        self.assertEqual(self.client.get(self.endpoint).json()["result"], prior)

    def test_shared_fifo_worker_claim_and_global_queue_limits(self):
        review = self.client.post(
            "/api/v1/reviews", json={"repository_id": self.repository["id"]}
        ).json()
        index = self.submit()
        with ThreadPoolExecutor(2) as pool:
            claims = [
                f.result()
                for f in [
                    pool.submit(self.worker.store.claim),
                    pool.submit(self.worker.index_store.claim),
                ]
            ]
        self.assertEqual([job["id"] for job in claims if job], [review["id"]])
        self.assertIsNone(self.worker.index_store.claim())
        self.worker.store.finish(review["id"], "failed")
        self.assertEqual(self.process(index)["status"], "completed")
        earlier = self.submit()
        later = self.client.post(
            "/api/v1/reviews", json={"repository_id": self.repository["id"]}
        ).json()
        self.assertIsNone(self.worker.store.claim())
        self.assertEqual(self.process(earlier)["status"], "completed")
        self.assertEqual(self.worker.store.claim()["id"], later["id"])
        self.worker.store.finish(later["id"], "failed")
        with patch("codetrace_backend.jobs_store.MAX_JOBS", 1):
            self.assertEqual(self.client.post(self.endpoint, json={}).status_code, 409)

    def test_pagination_auth_csrf_clear_and_registration_cascade(self):
        self.process(self.submit())
        page = self.client.get(self.endpoint + "/files", params={"limit": 1}).json()
        self.assertEqual(page["total"], 1)
        self.assertNotIn("symbols", page["items"][0])
        self.assertEqual(
            self.client.get(self.endpoint + "/files", params={"offset": 1}).json()["items"], []
        )
        self.client.headers.pop("Authorization")
        self.assertEqual(self.client.get(self.endpoint).status_code, 401)
        session = self.client.post(
            "/api/v1/session",
            json={"token": test_reviews.TOKEN},
            headers={"Origin": self.settings.origin},
        ).json()
        self.assertIn(COOKIE_NAME, self.client.cookies)
        self.assertEqual(
            self.client.post(
                self.endpoint, json={}, headers={"Origin": self.settings.origin}
            ).status_code,
            403,
        )
        headers = {"Origin": self.settings.origin, "X-CSRF-Token": session["csrf_token"]}
        cleared = self.client.delete(self.endpoint, headers=headers)
        self.assertEqual(cleared.json(), {"deleted_files": 1, "deleted_jobs": 1})
        self.client.headers["Authorization"] = f"Bearer {test_reviews.TOKEN}"
        job = self.process(self.submit())
        self.assertEqual(
            self.client.delete(f"/api/v1/repositories/{self.repository['id']}").status_code, 204
        )
        self.assertEqual(self.client.get(f"/api/v1/index-jobs/{job['id']}").status_code, 404)
        self.assertTrue((self.repo / "sample.py").is_file())

    def test_recovery_preserves_completed_generation_interrupts_running_and_resumes_queued(self):
        first = self.process(self.submit())
        running = self.submit()
        self.assertEqual(self.worker.index_store.claim()["id"], running["id"])
        self.worker.index_store.recover()
        self.assertEqual(self.worker.index_store.get(running["id"])["status"], "interrupted")
        queued = self.submit()
        self.worker.index_store.recover()
        self.assertEqual(self.process(queued)["status"], "completed")
        self.assertIsNotNone(first["result"])
        self.assertEqual(self.worker.index_store.get(first["id"])["status"], "completed")

    def test_non_utf8_git_manifest_fixture_is_counted_without_retaining_filename(self):
        from codetrace_backend.indexing.reader import manifest

        service = self.app.state.index_service.repositories
        repository = service.open_repository(service.database.get(self.repository["id"]))
        raw = b"100644 " + b"a" * 40 + b" 0\tbad-\xff.py\0"
        with patch.object(repository, "git", return_value=raw):
            candidates, excluded = manifest(repository, [])
        self.assertEqual(candidates, [])
        self.assertEqual(excluded, 1)

    def test_total_byte_budget_and_changed_root_preserve_boundaries(self):
        (self.repo / "sample.py").write_text("#" + "x" * 699)
        (self.repo / "second.py").write_text("#" + "y" * 699)
        git(self.repo, "add", "second.py")
        limited = self.process(self.submit({"limits": {"max_total_bytes": 1024}}))
        self.assertEqual(limited["result"]["bytes_read"], 700)
        self.assertEqual(limited["result"]["files_skipped"], 1)
        prior = self.client.get(self.endpoint).json()["result"]
        job = self.submit()
        self.repo.rename(self.root / "original-repo")
        from repo_fixtures import make_repository

        make_repository(self.repo)
        failed = self.process(job)
        self.assertEqual(failed["error_code"], "REPOSITORY_IDENTITY_CHANGED")
        self.assertEqual(self.client.get(self.endpoint).json()["result"], prior)

    def test_directory_swap_after_path_validation_cannot_read_outside_root(self):
        from codetrace_backend.indexing.reader import input_file

        package = self.repo / "package"
        package.mkdir()
        (package / "file.py").write_text("inside = 1\n")
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "file.py").write_text("outside = 'must not read'\n")
        service = self.app.state.index_service.repositories
        repository = service.open_repository(service.database.get(self.repository["id"]))
        safe_path = repository.safe_path

        def swap(path):
            result = safe_path(path)
            package.rename(self.repo / "original-package")
            package.symlink_to(outside, target_is_directory=True)
            return result

        with patch.object(repository, "safe_path", side_effect=swap):
            source, signature, _ = input_file(
                repository, "package/file.py", "100644", 1024, lambda: None
            )
        self.assertIsNone(source)
        self.assertEqual(signature[0], "unavailable")

    def test_shutdown_interrupts_index_build_and_keeps_previous_generation(self):
        self.process(self.submit())
        prior = self.client.get(self.endpoint).json()["result"]
        (self.repo / "sample.py").write_text("def changed(): pass\n")
        job = self.submit()
        entered, release = threading.Event(), threading.Event()
        original = extractor.extract

        def slow(*args):
            entered.set()
            self.assertTrue(release.wait(3))
            return original(*args)

        with patch.object(extractor, "extract", side_effect=slow):
            future = self.client.portal.start_task_soon(self.worker.process_one)
            try:
                self.assertTrue(entered.wait(2))
                self.client.portal.call(self.worker.close)
            finally:
                release.set()
                future.result(3)
        interrupted = self.client.get(f"/api/v1/index-jobs/{job['id']}").json()
        self.assertEqual(interrupted["status"], "interrupted")
        self.assertEqual(interrupted["error_code"], "SERVICE_STOPPED")
        self.assertEqual(self.client.get(self.endpoint).json()["result"], prior)


class IndexCliTests(unittest.TestCase):
    setUp = test_cli.CliIntegrationTests.setUp
    cli = test_cli.CliIntegrationTests.cli
    start_server = test_cli.CliIntegrationTests.start_server

    def test_actual_cli_index_refresh_restart_and_clear(self):
        from repo_fixtures import make_repository

        process, _ = self.start_server()
        repo = make_repository(self.root / "repo")
        (repo / "sample.py").write_text(SOURCE)
        registered = self.cli("repositories", extra=("register", str(repo), "--trust"))
        identifier = json.loads(registered.stdout)["id"]
        started = self.cli(
            "index", extra=("start", identifier, "--idempotency-key", "cli-index-key")
        )
        self.assertEqual(started.returncode, 0, started.stderr)
        job = json.loads(started.stdout)
        done = self.cli("index", extra=("wait", job["id"]))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["result"]["symbols"], 3)
        detail = self.cli("index", extra=("file", identifier, "sample.py"))
        self.assertEqual(
            json.loads(detail.stdout)["symbols"][1]["qualified_name"], "Worker.execute"
        )
        self.assertEqual(self.cli("stop").returncode, 0)
        process.wait(5)
        self.start_server()
        restored = self.cli("index", extra=("status", identifier))
        self.assertEqual(json.loads(restored.stdout)["result"]["generation_id"], job["id"])
        self.assertEqual(self.cli("index", extra=("clear", identifier)).returncode, 1)
        self.assertEqual(self.cli("index", extra=("clear", identifier, "--yes")).returncode, 0)
        self.assertEqual((repo / "sample.py").read_text(), SOURCE)
        self.assertEqual(git(repo, "show", ":sample.py"), b"value = 1\n")


class IndexMigrationTests(unittest.TestCase):
    def test_schema_four_backup_preserves_model_job_feedback_keys_and_retention(self):
        import sqlite3
        import tempfile
        from contextlib import closing
        from pathlib import Path

        from test_storage import record

        from codetrace_backend.history import HistoryStore
        from codetrace_backend.jobs_store import JobStore, fingerprint
        from codetrace_backend.storage import MIGRATIONS, Database

        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "state/data.sqlite3")
            with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:4]):
                database.initialise()
                repo = database.register(record(), True)
            with database.connection() as connection:
                connection.execute(
                    """INSERT INTO jobs
                    (id, repository_id, kind, status, scope, paths_json, snapshot_hash, limits_json, exclusions_json,
                     request_hash, idempotency_hash, created_at, provider, provider_options_json, result_json)
                    VALUES ('old-job', ?, 'review', 'completed', 'unstaged', '[]', ?, '{}', '[]', 'old-request', ?,
                            '2026-11-30T00:00:00+00:00', 'local_model', ?, '{"summary":"old result"}')""",
                    (repo["id"], "a" * 64, fingerprint("old-key"), '{"model":"fixture-code:1"}'),
                )
                connection.execute(
                    "INSERT INTO findings VALUES ('old-finding', 'old-job', 'old-fingerprint', '{}')"
                )
                connection.execute(
                    "INSERT INTO finding_feedback VALUES ('old-finding', 'useful', '2026-11-30T00:00:00+00:00')"
                )
                connection.execute("UPDATE history_retention SET max_terminal_jobs=100")
            database.initialise()
            store = JobStore(database)
            old = store.replay("old-key", "old-request")
            self.assertEqual(old["result"]["summary"], "old result")
            self.assertEqual(old["local_model"]["model"], "fixture-code:1")
            self.assertEqual(
                HistoryStore(database).feedback("old-job")["items"][0]["rating"], "useful"
            )
            self.assertEqual(database.status()["schema_version"], 7)
            backup = next(database.path.parent.glob("*.bak"))
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            with closing(sqlite3.connect(backup)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 4)
                self.assertEqual(
                    json.loads(connection.execute("SELECT result_json FROM jobs").fetchone()[0])[
                        "summary"
                    ],
                    "old result",
                )
            with database.connection() as connection:
                self.assertIsNone(connection.execute("PRAGMA foreign_key_check").fetchone())
                self.assertEqual(
                    connection.execute(
                        "SELECT max_terminal_jobs FROM history_retention"
                    ).fetchone()[0],
                    100,
                )
