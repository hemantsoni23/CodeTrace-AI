import asyncio
import copy
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import test_cli
import test_reviews
from model_fixtures import MODEL, OUTPUT, ModelServer, snapshot
from pydantic import ValidationError
from repo_fixtures import make_repository
from test_storage import record

from codetrace_backend.errors import ServiceError
from codetrace_backend.history import HistoryStore
from codetrace_backend.jobs_store import JobStore, fingerprint
from codetrace_backend.local_runtime import LocalRuntime
from codetrace_backend.model_context import collect_context, encode_context
from codetrace_backend.model_output import validate_model_output
from codetrace_backend.providers import DeterministicProvider, FixtureProvider, LocalModelProvider
from codetrace_backend.repositories import RepositoryService
from codetrace_backend.review_rules import ReviewCancelled
from codetrace_backend.reviews import ReviewService, ReviewWorker
from codetrace_backend.schemas import LocalModelOptions, ReviewCreate, RuntimeProbe
from codetrace_backend.storage import MIGRATIONS, Database


async def stage(value):
    pass


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.server = ModelServer()
        self.addCleanup(self.server.close)
        self.options = LocalModelOptions(
            runtime_url=self.server.origin, model=MODEL, local_only=True
        )
        self.cancel = threading.Event()

    def test_explicit_loopback_and_provider_configuration(self):
        for url in [
            "https://127.0.0.1:11434",
            "http://localhost:11434",
            "http://127.1:11434",
            "http://127.0.0.1:11434/",
            "http://127.0.0.1:11434?secret=x",
            "http://user:secret@127.0.0.1:11434",
            "http://127.0.0.1:99999",
        ]:
            with self.assertRaises(ValidationError):
                RuntimeProbe(runtime_url=url, local_only=True)
        for value in [False, 1, "true", None]:
            with self.assertRaises(ValidationError):
                RuntimeProbe(local_only=value)

    async def test_deterministic_provider_is_offline_and_common_health_is_typed(self):
        provider = DeterministicProvider()
        self.assertEqual((await provider.health()).provider, "deterministic")
        result = await provider.review(snapshot(), self.cancel, stage)
        self.assertEqual(result["provider"], "deterministic")
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(self.server.requests, [])

    async def test_environment_proxy_and_credentials_are_not_forwarded_and_unavailable_is_safe(
        self,
    ):
        with patch.dict(
            os.environ,
            {
                "HTTP_PROXY": "http://invalid.invalid:1",
                "ALL_PROXY": "http://invalid.invalid:1",
                "NO_PROXY": "",
            },
        ):
            self.assertEqual((await LocalRuntime(self.server.origin).inspect(MODEL)).state, "ready")
        for _, _, _, headers in self.server.requests:
            self.assertNotIn("Authorization", headers)
            self.assertNotIn("Cookie", headers)
            self.assertNotIn("X-CSRF-Token", headers)
        self.server.close()
        with self.assertRaises(ServiceError) as caught:
            await LocalRuntime(self.server.origin).inspect(MODEL)
        self.assertEqual(caught.exception.code, "MODEL_RUNTIME_UNAVAILABLE")

    async def test_readiness_filters_cloud_and_missing_without_generating(self):
        ready = await LocalRuntime(self.server.origin).inspect(MODEL)
        self.assertEqual(ready.state, "ready")
        self.assertEqual(ready.models[0].digest, "b" * 64)
        self.server.cloud = True
        self.assertEqual(
            (await LocalRuntime(self.server.origin).inspect(MODEL)).state, "model_missing"
        )
        self.assertFalse(any(path == "/api/chat" for _, path, _, _ in self.server.requests))

    async def test_one_invalid_retry_then_validated_metadata_and_no_raw_answer_persistence(self):
        self.server.answers = ["secret-invalid-answer", json.dumps(OUTPUT)]
        result = await LocalModelProvider(self.options).review(snapshot(), self.cancel, stage)
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(result["provider"], "local_model")
        self.assertEqual(result["model"], MODEL)
        self.assertEqual(result["prompt_tokens"], 123)
        self.assertEqual(result["completion_tokens"], 42)
        self.assertEqual(len(result["findings"]), 1)
        self.assertNotIn("secret-invalid-answer", json.dumps(result))
        chats = [body for _, path, body, _ in self.server.requests if path == "/api/chat"]
        self.assertEqual(len(chats), 2)
        self.assertFalse(chats[0]["stream"])
        self.assertEqual(chats[0]["tools"], [])
        self.assertIn("untrusted", chats[0]["messages"][0]["content"])
        self.assertLessEqual(len(chats[0]["messages"][1]["content"].encode()), 8192)

    async def test_persistent_invalid_output_is_atomic_and_stops_after_two(self):
        bad = copy.deepcopy(OUTPUT)
        bad["findings"][0]["path"] = "../secret.py"
        self.server.answers = [json.dumps(bad)]
        with self.assertRaises(ServiceError) as caught:
            await LocalModelProvider(self.options).review(snapshot(), self.cancel, stage)
        self.assertEqual(caught.exception.code, "MODEL_OUTPUT_INVALID")
        self.assertEqual(sum(path == "/api/chat" for _, path, _, _ in self.server.requests), 2)

    async def test_deadline_and_cancellation_close_wait_without_fallback(self):
        self.server.delay = 0.5
        options = self.options.model_copy(update={"timeout_seconds": 0.05})
        with self.assertRaises(ServiceError) as caught:
            await LocalModelProvider(options).review(snapshot(), self.cancel, stage)
        self.assertEqual(caught.exception.code, "MODEL_TIMEOUT")
        asyncio.get_running_loop().call_later(0.05, self.cancel.set)
        started = time.monotonic()
        with self.assertRaises(ReviewCancelled):
            await LocalModelProvider(self.options).review(snapshot(), self.cancel, stage)
        self.assertLess(time.monotonic() - started, 0.4)

    async def test_runtime_redirect_encoding_and_size_are_rejected(self):
        self.server.status = 302
        with self.assertRaises(ServiceError):
            await LocalRuntime(self.server.origin).inspect()
        self.assertEqual(len(self.server.requests), 1)
        self.server.status = 200
        self.server.encoding = "gzip"
        with self.assertRaises(ServiceError):
            await LocalRuntime(self.server.origin).inspect()
        self.server.encoding = None
        with patch("codetrace_backend.local_runtime.MAX_RUNTIME_BYTES", 10):
            with self.assertRaises(ServiceError):
                await LocalRuntime(self.server.origin).inspect()

    async def test_fixture_is_explicit_and_empty_context_never_calls_model(self):
        result = await FixtureProvider(OUTPUT).review(snapshot(), self.cancel, stage)
        self.assertEqual(result["provider"], "fixture")
        self.assertIn("no model", result["summary"])
        empty = snapshot()
        empty["files"][0]["added_lines"] = []
        result = await LocalModelProvider(self.options).review(empty, self.cancel, stage)
        self.assertEqual(result["checks_run"], 0)
        self.assertEqual(self.server.requests, [])

    def test_context_budget_and_evidence_membership_bounds(self):
        context, _, _ = collect_context(snapshot(), 1024, self.cancel)
        self.assertLessEqual(len(encode_context(context).encode()), 1024)
        for mutate in [
            lambda f: f.update(line_end=999),
            lambda f: f.update(line_start=True),
            lambda f: f.update(path="missing.py"),
            lambda f: f.update(line_start=1, line_end=1),
        ]:
            value = copy.deepcopy(OUTPUT)
            mutate(value["findings"][0])
            altered = copy.deepcopy(context)
            altered["files"][0]["added_lines"] = [3, 4]
            with self.assertRaises(ServiceError):
                validate_model_output(json.dumps(value), altered, self.cancel)
        duplicate = {"findings": [OUTPUT["findings"][0], OUTPUT["findings"][0]]}
        self.assertEqual(len(validate_model_output(json.dumps(duplicate), context, self.cancel)), 1)
        huge = snapshot()
        huge["files"][0]["after"] = "x" * 10000
        huge["files"][0]["added_lines"] = [1]
        context, skipped, limitations = collect_context(huge, 1024, self.cancel)
        self.assertEqual(context["files"], [])
        self.assertTrue(skipped)
        self.assertTrue(any("truncated" in item for item in limitations))


class ModelJobTests(unittest.TestCase):
    setUp = test_reviews.ReviewApiTests.setUp
    get = test_reviews.ReviewApiTests.get

    def runtime(self):
        server = ModelServer()
        self.addCleanup(server.close)
        return server, {"runtime_url": server.origin, "model": MODEL, "local_only": True}

    def submit(self, options, key="model-job-key"):
        result = self.client.post(
            "/api/v1/reviews",
            json={
                "repository_id": self.repository["id"],
                "provider": "local_model",
                "local_model": options,
            },
            headers={"Idempotency-Key": key},
        )
        self.assertEqual(result.status_code, 202, result.text)
        return result.json()

    def test_provider_failure_retry_preserves_configuration_and_no_partial_result(self):
        server, options = self.runtime()
        server.answers = ["not JSON"]
        job = self.submit(options)
        self.client.portal.call(self.worker.process_one)
        result = self.get(job["id"])
        self.assertEqual(result["error_code"], "MODEL_OUTPUT_INVALID")
        self.assertIsNone(result["result"])
        self.assertEqual(self.submit(options)["id"], job["id"])
        retried = self.client.post(f"/api/v1/jobs/{job['id']}/retry").json()
        self.assertEqual(retried["provider"], "local_model")
        self.assertEqual(retried["local_model"], result["local_model"])
        server.answers = [json.dumps({"findings": []})]
        self.client.portal.call(self.worker.process_one)
        self.assertEqual(self.get(retried["id"])["status"], "completed")

    def test_waiting_stage_and_cancel_are_persisted_without_findings(self):
        server, options = self.runtime()
        server.delay = 0.5
        job = self.submit(options)
        future = self.client.portal.start_task_soon(self.worker.process_one)
        self.assertTrue(server.chat_started.wait(2))
        self.assertEqual(self.get(job["id"])["stage"], "waiting_for_model")
        self.client.post(f"/api/v1/jobs/{job['id']}/cancel")
        future.result(2)
        value = self.get(job["id"])
        self.assertEqual(value["status"], "cancelled")
        self.assertIsNone(value["result"])

    def test_readiness_auth_csrf_and_explicit_options(self):
        server, options = self.runtime()
        response = self.client.post("/api/v1/providers/local-model/inspect", json=options)
        self.assertEqual(response.json()["state"], "ready")
        for payload in [
            {"repository_id": self.repository["id"], "provider": "local_model"},
            {"repository_id": self.repository["id"], "local_model": options},
        ]:
            self.assertEqual(self.client.post("/api/v1/reviews", json=payload).status_code, 422)
        self.client.headers.pop("Authorization")
        self.assertEqual(
            self.client.post("/api/v1/providers/local-model/inspect", json=options).status_code, 401
        )

        session = self.client.post(
            "/api/v1/session",
            headers={"Origin": self.settings.origin},
            json={"token": test_reviews.TOKEN},
        ).json()
        self.assertEqual(
            self.client.post(
                "/api/v1/providers/local-model/inspect",
                headers={"Origin": self.settings.origin},
                json=options,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/providers/local-model/inspect",
                headers={"Origin": self.settings.origin, "X-CSRF-Token": session["csrf_token"]},
                json=options,
            ).status_code,
            200,
        )


class ProviderCliTests(unittest.TestCase):
    setUp = test_cli.CliIntegrationTests.setUp
    cli = test_cli.CliIntegrationTests.cli
    start_server = test_cli.CliIntegrationTests.start_server

    def test_actual_cli_model_contract_and_safe_unavailable_state(self):
        server = ModelServer()
        self.addCleanup(server.close)
        self.start_server()
        repository = make_repository(self.root / "model review")
        source = "try:\n    work()\nexcept:\n    pass\n"
        (repository / "sample.py").write_text(source)
        registered = self.cli("repositories", extra=("register", str(repository), "--trust"))
        identifier = json.loads(registered.stdout)["id"]
        ready = self.cli(
            "reviews",
            extra=(
                "provider",
                "--runtime-url",
                server.origin,
                "--model",
                MODEL,
                "--confirm-local-only",
            ),
        )
        self.assertEqual(json.loads(ready.stdout)["state"], "ready")
        submitted = self.cli(
            "reviews",
            extra=(
                "start",
                identifier,
                "--provider",
                "local_model",
                "--runtime-url",
                server.origin,
                "--model",
                MODEL,
                "--confirm-local-only",
            ),
        )
        self.assertEqual(submitted.returncode, 0, submitted.stderr)
        job = json.loads(submitted.stdout)
        completed = self.cli("jobs", extra=("wait", job["id"], "--timeout", "5"))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)["result"]
        self.assertEqual(result["provider"], "local_model")
        self.assertEqual(result["model"], MODEL)
        self.assertEqual(result["findings"][0]["rule_id"], "LLM001")
        self.assertEqual((repository / "sample.py").read_text(), source)
        server.cloud = True
        missing = self.cli(
            "reviews",
            extra=(
                "provider",
                "--runtime-url",
                server.origin,
                "--model",
                MODEL,
                "--confirm-local-only",
            ),
        )
        self.assertEqual(json.loads(missing.stdout)["state"], "model_missing")


class ProviderMigrationTests(unittest.TestCase):
    def test_additive_v3_upgrade_preserves_retry_feedback_and_idempotency(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / "state/data.sqlite3")
            with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:3]):
                db.initialise()
                repo = db.register(record(), True)
            legacy_identity = fingerprint(
                {
                    "request": {
                        "repository_id": repo["id"],
                        "scope": "unstaged",
                        "paths": [],
                        "snapshot_hash": None,
                    },
                    "retry_of": None,
                }
            )
            parent = "11111111-1111-4111-8111-111111111111"
            child = "22222222-2222-4222-8222-222222222222"
            with db.connection() as connection:
                for identifier in (parent, child):
                    connection.execute(
                        """INSERT INTO jobs (id, repository_id, kind, status, scope, paths_json, snapshot_hash, limits_json, exclusions_json, request_hash, idempotency_hash, retry_of, created_at)
                        VALUES (?, ?, 'review', 'cancelled', 'unstaged', '[]', ?, '{}', '[]', ?, ?, ?, '2026-11-29T00:00:00+00:00')""",
                        (
                            identifier,
                            repo["id"],
                            "a" * 64,
                            legacy_identity,
                            fingerprint("legacy-key") if identifier == parent else None,
                            parent if identifier == child else None,
                        ),
                    )
                connection.execute(
                    "INSERT INTO findings VALUES ('finding', ?, 'hash', '{}')", (parent,)
                )
                connection.execute(
                    "INSERT INTO finding_feedback VALUES ('finding', 'useful', '2026-11-29T00:00:00+00:00')"
                )
            db.initialise()
            store = JobStore(db)
            self.assertEqual(store.get(child)["retry_of"], parent)
            self.assertEqual(store.get(parent)["provider"], "deterministic")
            self.assertEqual(store.replay("legacy-key", legacy_identity)["id"], parent)
            self.assertEqual(HistoryStore(db).feedback(parent)["items"][0]["rating"], "useful")
            backup = next(db.path.parent.glob("*.bak"))
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            with closing(sqlite3.connect(backup)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 3)
                self.assertEqual(connection.execute("SELECT count(*) FROM jobs").fetchone()[0], 2)
            self.assertEqual(store.list(10, 0, None, None)["total"], 2)
            repositories = RepositoryService(db)
            service = ReviewService(store, repositories, ReviewWorker(store, repositories))
            replay = asyncio.run(
                service.submit(ReviewCreate(repository_id=repo["id"]), "legacy-key")
            )
            self.assertEqual(replay["id"], parent)
