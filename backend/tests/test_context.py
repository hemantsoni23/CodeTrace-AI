import copy
import json
import threading
import unittest
from unittest.mock import patch

import test_reviews
from model_fixtures import MODEL, OUTPUT, ModelServer
from repo_fixtures import git

from codetrace_backend.errors import ServiceError
from codetrace_backend.model_context import encode_context
from codetrace_backend.model_output import validate_model_output

SOURCE = "from helpers import work\n\ndef load():\n    try:\n        return work()\n    except:\n        pass\n"
HELPER = (
    "def work(value=1):\n    marker = 'literalneedle'\n    # commentneedle\n    return value * 2\n"
)


class ContextApiTests(unittest.TestCase):
    setUp = test_reviews.ReviewApiTests.setUp

    @property
    def base(self):
        return f"/api/v1/repositories/{self.repository['id']}"

    def index(self, untracked=None):
        (self.repo / "sample.py").write_text(SOURCE)
        (self.repo / "helpers.py").write_text(HELPER)
        git(self.repo, "add", "helpers.py")
        response = self.client.post(self.base + "/index", json={"untracked_paths": untracked or []})
        self.assertEqual(response.status_code, 202, response.text)
        self.client.portal.call(self.worker.process_one)
        job = self.client.get("/api/v1/index-jobs/" + response.json()["id"]).json()
        self.assertEqual(job["status"], "completed", job)
        return job

    def preview(self, mode="related", **kwargs):
        response = self.client.post(
            self.base + "/context/preview", json={"context": {"mode": mode}, **kwargs}
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def source(self, path="helpers.py", **kwargs):
        metadata = self.client.get(self.base + "/index/file", params={"path": path}).json()
        return self.client.get(
            self.base + "/source",
            params={
                "path": path,
                "generation_id": metadata["generation_id"],
                "content_hash": metadata["content_hash"],
                **kwargs,
            },
        )

    def test_search_kinds_ranking_pagination_literal_sql_and_identifier_privacy(self):
        self.index()
        for kind, query in [("filename", "helpers.py"), ("symbol", "work"), ("lexical", "marker")]:
            page = self.client.get(
                self.base + "/search", params={"q": query, "kind": kind, "limit": 1}
            ).json()
            self.assertEqual(page["items"][0]["path"], "helpers.py")
            self.assertEqual(page["items"][0]["kind"], kind)
            self.assertEqual(page["freshness"], "not_checked")
            self.assertTrue(page["items"][0]["reasons"])
        page = self.client.get(self.base + "/search", params={"q": "work"}).json()
        self.assertEqual(page["items"][0]["kind"], "symbol")
        self.assertEqual(page["items"][0]["line_start"], 1)
        self.assertEqual(
            self.client.get(
                self.base + "/search", params={"q": "work", "offset": page["total"]}
            ).json()["items"],
            [],
        )
        for query in ("literalneedle", "commentneedle", "' OR 1=1 --", "%"):
            self.assertEqual(
                self.client.get(
                    self.base + "/search", params={"q": query, "kind": "lexical"}
                ).json()["total"],
                0,
            )
        self.assertEqual(
            self.client.get(self.base + "/search", params={"q": "   "}).status_code, 422
        )
        self.assertEqual(
            self.client.get(
                self.base + "/search", params={"q": "x", "kind": "unsupported"}
            ).status_code,
            422,
        )

    def test_checked_source_rejects_changed_hash_generation_ranges_and_paths(self):
        self.index()
        current = self.source()
        self.assertEqual(current.status_code, 200, current.text)
        self.assertEqual(current.json()["freshness"], "matched_at_read")
        self.assertEqual(current.json()["lines"][0]["text"], "def work(value=1):")
        self.assertEqual(self.source(line_start=999, line_end=1000).status_code, 422)
        old = current.json()
        (self.repo / "helpers.py").write_text("def changed(): pass\n")
        self.assertEqual(self.source().json()["error"]["code"], "SOURCE_CHANGED")
        self.index()
        response = self.client.get(
            self.base + "/source",
            params={
                "path": "helpers.py",
                "generation_id": old["generation_id"],
                "content_hash": old["content_hash"],
            },
        )
        self.assertEqual(response.json()["error"]["code"], "INDEX_CHANGED")
        self.assertEqual(
            self.client.get(
                self.base + "/source",
                params={
                    "path": "../outside.py",
                    "generation_id": old["generation_id"],
                    "content_hash": old["content_hash"],
                },
            ).status_code,
            404,
        )

    def test_ast_preview_uses_enclosing_definition_without_index_and_preserves_diff_mode(self):
        original = (
            "from helpers import work\n\ndef load():\n"
            + "".join(f"    value{i} = {i}\n" for i in range(25))
            + "    return work()\n"
        )
        (self.repo / "sample.py").write_text(original)
        git(self.repo, "add", "sample.py")
        (self.repo / "sample.py").write_text(original.replace("value15 = 15", "value15 = 42"))
        diff = self.preview("diff_only")
        structured = self.preview("diff_ast")
        diff_lines = {line["line"] for line in diff["model_input"]["files"][0]["after"]}
        ast_lines = {line["line"] for line in structured["model_input"]["files"][0]["after"]}
        self.assertNotIn(3, diff_lines)
        self.assertIn(3, ast_lines)
        self.assertEqual(structured["selection"]["effective"], "diff_ast")
        self.assertTrue(
            any(item["role"] == "enclosing_definition" for item in structured["selection"]["items"])
        )
        self.assertIsNone(self.client.get(self.base + "/index").json()["result"])
        with self.app.state.index_service.store.database.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM index_jobs").fetchone()[0], 0)

    def test_related_preview_checks_tracked_candidates_and_is_not_finding_evidence(self):
        self.index()
        response = self.preview()
        self.assertEqual(response["selection"]["effective"], "related")
        related = response["model_input"]["related"]
        self.assertEqual(related[0]["path"], "helpers.py")
        self.assertIn("def work", related[0]["lines"][0]["text"])
        self.assertTrue(related[0]["reasons"])
        self.assertLessEqual(len(encode_context(response["model_input"]).encode()), 8192)
        invalid = copy.deepcopy(OUTPUT)
        invalid["findings"][0].update(path="helpers.py", line_start=1, line_end=1)
        with self.assertRaises(ServiceError):
            validate_model_output(json.dumps(invalid), response["model_input"], threading.Event())
        with self.app.state.index_service.store.database.connection() as connection:
            self.assertNotIn("literalneedle", "\n".join(connection.iterdump()))

    def test_untracked_index_entries_require_explicit_source_choice_and_are_not_auto_related(self):
        (self.repo / "other.py").write_text("def work(value=1): return value\n")
        self.index(["other.py"])
        self.assertEqual(self.source("other.py").status_code, 200)
        response = self.preview()
        self.assertNotIn("other.py", [file["path"] for file in response["model_input"]["related"]])

    def test_invalid_ast_missing_index_and_small_budget_have_visible_fallback(self):
        (self.repo / "sample.py").write_text(SOURCE)
        missing = self.preview()
        self.assertTrue(
            any("No index generation" in item for item in missing["selection"]["limitations"])
        )
        (self.repo / "sample.py").write_text("def broken(:\n")
        invalid = self.preview()
        self.assertEqual(invalid["selection"]["effective"], "diff_only")
        self.assertTrue(invalid["selection"]["skipped"])
        self.index()
        small = self.preview(max_bytes=1024)
        self.assertLessEqual(len(encode_context(small["model_input"]).encode()), 1024)
        self.assertLessEqual(small["selection"]["related_files"], 3)

    def test_staged_ast_uses_staged_source_even_when_worktree_differs(self):
        (self.repo / "sample.py").write_text("def staged_name():\n    return 1\n")
        git(self.repo, "add", "sample.py")
        (self.repo / "sample.py").write_text("def saved_name():\n    return 2\n")
        result = self.preview("diff_ast", scope="staged")
        encoded = json.dumps(result["model_input"])
        self.assertIn("staged_name", encoded)
        self.assertNotIn("saved_name", encoded)
        self.assertTrue(
            all(item["source_scope"] == "staged" for item in result["selection"]["items"])
        )

    def test_context_preview_auth_csrf_and_deadline_do_not_submit_jobs(self):
        (self.repo / "sample.py").write_text(SOURCE)
        with patch("codetrace_backend.review_context.monotonic", side_effect=[0, 100]):
            self.assertEqual(
                self.client.post(
                    self.base + "/context/preview", json={"context": {"mode": "diff_ast"}}
                ).status_code,
                504,
            )
        self.assertEqual(self.client.get("/api/v1/jobs").json()["total"], 0)
        self.client.headers.pop("Authorization")
        self.assertEqual(
            self.client.get(self.base + "/search", params={"q": "load"}).status_code, 401
        )
        session = self.client.post(
            "/api/v1/session",
            json={"token": test_reviews.TOKEN},
            headers={"Origin": self.settings.origin},
        ).json()
        self.assertEqual(
            self.client.post(
                self.base + "/context/preview", json={}, headers={"Origin": self.settings.origin}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                self.base + "/context/preview",
                json={},
                headers={"Origin": self.settings.origin, "X-CSRF-Token": session["csrf_token"]},
            ).status_code,
            200,
        )

    def test_model_job_consumes_selected_context_keeps_metadata_only_and_rechecks_related_source(
        self,
    ):
        self.index()
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        runtime.delay = 0.25
        answer = copy.deepcopy(OUTPUT)
        answer["findings"][0].update(line_start=6, line_end=7)
        runtime.answers = [json.dumps(answer)]
        options = {
            "provider": "local_model",
            "local_model": {"runtime_url": runtime.origin, "model": MODEL, "local_only": True},
            "context": {"mode": "related"},
        }
        submitted = self.client.post(
            "/api/v1/reviews", json={"repository_id": self.repository["id"], **options}
        )
        self.assertEqual(submitted.status_code, 202, submitted.text)
        future = self.client.portal.start_task_soon(self.worker.process_one)
        self.assertTrue(runtime.chat_started.wait(3))
        (self.repo / "helpers.py").write_text("def modified(): pass\n")
        future.result(4)
        job = self.client.get("/api/v1/jobs/" + submitted.json()["id"]).json()
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(job["result"]["context_scope"], "related")
        self.assertTrue(job["result"]["context_stale_at_completion"])
        sent = [body for _, route, body, _ in runtime.requests if route == "/api/chat"][0]
        self.assertIn("helpers.py", sent["messages"][1]["content"])
        with self.app.state.index_service.store.database.connection() as connection:
            self.assertNotIn("literalneedle", "\n".join(connection.iterdump()))

    def test_expanded_context_requires_model_and_retry_preserves_context_options(self):
        self.assertEqual(
            self.client.post(
                "/api/v1/reviews",
                json={"repository_id": self.repository["id"], "context": {"mode": "diff_ast"}},
            ).status_code,
            422,
        )
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        payload = {
            "repository_id": self.repository["id"],
            "provider": "local_model",
            "local_model": {"runtime_url": runtime.origin, "model": MODEL, "local_only": True},
            "context": {"mode": "related", "max_related_files": 2},
        }
        job = self.client.post(
            "/api/v1/reviews", json=payload, headers={"Idempotency-Key": "context-key-1"}
        ).json()
        self.client.post("/api/v1/jobs/" + job["id"] + "/cancel")
        retried = self.client.post("/api/v1/jobs/" + job["id"] + "/retry").json()
        self.assertEqual(retried["context"], job["context"])

    def test_checked_source_byte_limit_unicode_search_and_current_privacy_policy(self):
        self.index()
        identifier = "ß" * 40
        (self.repo / "Straße.py").write_text(
            f"def Straße(value):\n    {identifier} = value\n    return value\n"
        )
        git(self.repo, "add", "Straße.py")
        self.assertEqual(self.client.post(self.base + "/index", json={}).status_code, 202)
        self.client.portal.call(self.worker.process_one)
        page = self.client.get(
            self.base + "/search", params={"q": "STRASSE", "kind": "symbol"}
        ).json()
        self.assertEqual(page["items"][0]["path"], "Straße.py")
        metadata = self.client.get(self.base + "/index/file", params={"path": "Straße.py"}).json()
        self.assertTrue(all(len(term["term"]) <= 64 for term in metadata["terms"]))
        self.assertIn("identifier terms", " ".join(metadata["limitations"]))
        (self.repo / "helpers.py").write_text("#" + "x" * 40000)
        self.client.post(self.base + "/index", json={})
        self.client.portal.call(self.worker.process_one)
        response = self.source()
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["error"]["code"], "SOURCE_EXCERPT_TOO_LARGE")
        with self.app.state.index_service.store.database.connection() as connection:
            connection.execute(
                "UPDATE repositories SET exclusions_json=? WHERE id=?",
                (json.dumps(["Straße.py"]), self.repository["id"]),
            )
        self.assertNotEqual(self.source("Straße.py").status_code, 200)

    def test_cancel_during_context_collection_prevents_runtime_call_and_partial_result(self):
        from codetrace_backend.review_rules import ReviewCancelled

        self.index()
        runtime = ModelServer()
        self.addCleanup(runtime.close)
        submitted = self.client.post(
            "/api/v1/reviews",
            json={
                "repository_id": self.repository["id"],
                "provider": "local_model",
                "local_model": {"runtime_url": runtime.origin, "model": MODEL, "local_only": True},
                "context": {"mode": "related"},
            },
        ).json()
        with patch.object(self.worker.context, "prepare", side_effect=ReviewCancelled):
            self.client.portal.call(self.worker.process_one)
        job = self.client.get("/api/v1/jobs/" + submitted["id"]).json()
        self.assertEqual(job["status"], "cancelled")
        self.assertIsNone(job["result"])
        self.assertEqual(runtime.requests, [])


class RetrievalCliTests(unittest.TestCase):
    from test_cli import CliIntegrationTests

    setUp = CliIntegrationTests.setUp
    cli = CliIntegrationTests.cli
    start_server = CliIntegrationTests.start_server

    def test_actual_cli_search_source_preview_and_stale_error(self):
        from repo_fixtures import make_repository

        self.start_server()
        repo = make_repository(self.root / "repo")
        (repo / "sample.py").write_text(SOURCE)
        (repo / "helpers.py").write_text(HELPER)
        git(repo, "add", "helpers.py")
        registered = self.cli("repositories", extra=("register", str(repo), "--trust"))
        identifier = json.loads(registered.stdout)["id"]
        started = self.cli("index", extra=("start", identifier))
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertEqual(
            self.cli("index", extra=("wait", json.loads(started.stdout)["id"])).returncode, 0
        )
        searched = self.cli("index", extra=("search", identifier, "work", "--kind", "symbol"))
        self.assertEqual(searched.returncode, 0, searched.stderr)
        page = json.loads(searched.stdout)
        hit = page["items"][0]
        args = (
            "source",
            identifier,
            hit["path"],
            "--generation-id",
            page["generation_id"],
            "--content-hash",
            hit["content_hash"],
        )
        shown = self.cli("index", extra=args)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(json.loads(shown.stdout)["freshness"], "matched_at_read")
        preview = self.cli("index", extra=("context", identifier, "--mode", "related"))
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout)["selection"]["effective"], "related")
        (repo / "helpers.py").write_text("def changed(): pass\n")
        stale = self.cli("index", extra=args)
        self.assertEqual(stale.returncode, 1)
        self.assertIn("SOURCE_CHANGED", stale.stderr)


class ContextMigrationTests(unittest.TestCase):
    def test_schema_five_upgrade_preserves_index_review_keys_and_discloses_term_refresh(self):
        import sqlite3
        import tempfile
        from contextlib import closing
        from pathlib import Path

        from test_storage import record

        from codetrace_backend.indexing.search import IndexSearch
        from codetrace_backend.indexing.store import IndexStore
        from codetrace_backend.jobs_store import JobStore, fingerprint
        from codetrace_backend.storage import MIGRATIONS, Database

        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "state/data.sqlite3")
            with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:5]):
                database.initialise()
                repo = database.register(record(), True)
            generation = "33333333-3333-4333-8333-333333333333"
            summary = dict(
                path="sample.py",
                content_hash="a" * 64,
                extractor_version="python-3.13-ast-1",
                status="indexed",
                byte_count=22,
                line_count=1,
                symbols_count=1,
                imports_count=0,
                references_count=0,
                limitations=[],
            )
            symbol = dict(
                name="work",
                qualified_name="work",
                parent=None,
                kind="function",
                line_start=1,
                definition_line=1,
                line_end=1,
            )
            with database.connection() as connection:
                connection.execute(
                    "INSERT INTO indexed_files VALUES (?, 'sample.py', ?, 'python-3.13-ast-1', ?, '[]', '[]')",
                    (repo["id"], "a" * 64, json.dumps(summary)),
                )
                connection.execute(
                    "INSERT INTO indexed_symbols VALUES (?, 'sample.py', 0, 'work', 'work', ?)",
                    (repo["id"], json.dumps(symbol)),
                )
                connection.execute(
                    "INSERT INTO repository_indexes VALUES (?, ?, '2026-11-30T00:00:00Z', ?)",
                    (repo["id"], generation, json.dumps({"generation_id": generation})),
                )
                connection.execute(
                    """INSERT INTO jobs (id,repository_id,kind,status,scope,paths_json,snapshot_hash,limits_json,exclusions_json,request_hash,idempotency_hash,created_at)
                    VALUES ('old-review',?,'review','cancelled','unstaged','[]',?,'{}','[]','old-request',?,'2026-11-30T00:00:00Z')""",
                    (repo["id"], "a" * 64, fingerprint("old-review-key")),
                )
            database.initialise()
            job = JobStore(database).replay("old-review-key", "old-request")
            self.assertEqual(job["context"]["mode"], "diff_only")
            page = IndexSearch(IndexStore(database)).search(repo["id"], "work")
            self.assertEqual(page["items"][0]["kind"], "symbol")
            self.assertTrue(any("Refresh the index" in value for value in page["limitations"]))
            self.assertEqual(IndexStore(database).detail(repo["id"], "sample.py")["terms"], [])
            backup = next(database.path.parent.glob("*.bak"))
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            with closing(sqlite3.connect(backup)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 5)
                self.assertEqual(
                    connection.execute("SELECT name FROM indexed_symbols").fetchone()[0], "work"
                )
