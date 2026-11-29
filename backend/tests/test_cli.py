import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from uuid import uuid4

import httpx2
from repo_fixtures import git, make_repository

from codetrace_backend.client import LocalClient
from codetrace_backend.config import Settings
from codetrace_backend.errors import ServiceError
from codetrace_backend.files import read_token
from codetrace_backend.jobs_store import JobStore
from codetrace_backend.repositories import RepositoryService
from codetrace_backend.runtime import read_runtime
from codetrace_backend.schemas import ReviewCreate
from codetrace_backend.storage import Database


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class CliIntegrationTests(unittest.TestCase):
    def test_review_cli_finding_idempotency_restart_persistence_and_result_privacy(self):
        process, log = self.start_server()
        repository = make_repository(self.root / "review repo")
        source = "def load():\n    try:\n        return 1\n    except:\n        pass\n"
        (repository / "sample.py").write_text(source)
        registered = self.cli("repositories", extra=("register", str(repository), "--trust"))
        self.assertEqual(registered.returncode, 0, registered.stderr)
        identifier = json.loads(registered.stdout)["id"]
        submitted = self.cli(
            "reviews", extra=("start", identifier, "--idempotency-key", "cli-review-key")
        )
        self.assertEqual(submitted.returncode, 0, submitted.stderr)
        job = json.loads(submitted.stdout)
        replay = self.cli(
            "reviews", extra=("start", identifier, "--idempotency-key", "cli-review-key")
        )
        self.assertEqual(json.loads(replay.stdout)["id"], job["id"])
        completed = self.cli("jobs", extra=("wait", job["id"], "--timeout", "5"))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        finding = json.loads(completed.stdout)["result"]["findings"][0]
        self.assertEqual(finding["line_start"], 4)
        self.assertEqual((repository / "sample.py").read_text(), source)
        self.assertEqual(git(repository, "show", ":sample.py"), b"value = 1\n")
        self.assertEqual(self.cli("stop").returncode, 0)
        process.wait(5)
        self.start_server()
        restored = self.cli("jobs", extra=("show", job["id"]))
        self.assertEqual(json.loads(restored.stdout)["result"]["findings"][0]["id"], finding["id"])
        self.assertEqual(
            json.loads(self.cli("jobs", extra=("list", "--status", "completed")).stdout)["total"], 1
        )
        log.seek(0)
        output = log.read()
        self.assertNotIn(read_token(self.settings.token_file), output)
        self.assertNotIn(source, output)

    def test_real_service_recovers_seeded_running_and_queued_jobs_and_cli_wait_exit_codes(self):
        process, _ = self.start_server()
        repository = make_repository(self.root / "restart reviews")
        registered = self.cli("repositories", extra=("register", str(repository), "--trust"))
        identifier = json.loads(registered.stdout)["id"]
        self.assertEqual(self.cli("stop").returncode, 0)
        process.wait(5)
        database = Database(self.settings.database_file)
        store = JobStore(database)
        reader = RepositoryService(database)
        payload = ReviewCreate(repository_id=identifier).model_dump(mode="json")
        snapshot = reader.snapshot_sync(identifier, "unstaged", [], None)
        record = database.get(identifier)
        running = store.create(payload, snapshot, record, None, "running")
        store.claim()
        queued = store.create(payload, snapshot, record, None, "queued")
        self.start_server()
        interrupted = self.cli("jobs", extra=("wait", running["id"], "--timeout", "1"))
        self.assertEqual(interrupted.returncode, 2)
        self.assertEqual(json.loads(interrupted.stdout)["status"], "interrupted")
        completed = self.cli("jobs", extra=("wait", queued["id"], "--timeout", "5"))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        retried = self.cli(
            "jobs", extra=("retry", running["id"], "--idempotency-key", "retry-cli-key")
        )
        self.assertEqual(retried.returncode, 0, retried.stderr)
        self.assertEqual(json.loads(retried.stdout)["retry_of"], running["id"])
        invalid = self.cli("jobs", extra=("show", str(uuid4())))
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("JOB_NOT_FOUND", invalid.stderr)

    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory(prefix="codetrace service test "))
        self.root = Path(temporary)
        self.settings = Settings(self.root / "private state", port=free_port())
        self.environment = {
            key: value
            for key, value in os.environ.items()
            if key not in {"CODETRACE_DATA_DIR", "CODETRACE_PORT"}
        }

    def cli(self, command, *, extra=(), data_dir=None, timeout=12):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "codetrace_backend",
                command,
                *extra,
                "--data-dir",
                str(data_dir or self.settings.data_dir),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=self.environment,
        )

    def start_server(self):
        log = self.enterContext((self.root / f"server-{time.monotonic_ns()}.log").open("w+"))
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "codetrace_backend",
                "start",
                "--data-dir",
                str(self.settings.data_dir),
                "--port",
                str(self.settings.port),
            ],
            stdout=log,
            stderr=log,
            env=self.environment,
        )

        def cleanup():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

        self.addCleanup(cleanup)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if process.poll() is not None:
                log.seek(0)
                self.fail(f"Service exited during startup: {log.read()}")
            try:
                if self.settings.runtime_file.exists():
                    LocalClient(self.settings).health()
                    return process, log
            except (ServiceError, OSError):
                pass
            time.sleep(0.05)
        self.fail("Service did not become ready")

    def test_start_discovery_health_schema_stop_and_secret_free_output(self):
        process, log = self.start_server()
        metadata = read_runtime(self.settings)
        result = self.cli("health")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["instance_id"], metadata["instance_id"])
        schema = self.cli("schema")
        self.assertEqual(schema.returncode, 0, schema.stderr)
        self.assertIn("/api/v1/session", json.loads(schema.stdout)["paths"])
        stopped = self.cli("stop")
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertEqual(json.loads(stopped.stdout), {"status": "stopped"})
        process.wait(timeout=5)
        self.assertEqual(process.returncode, 0)
        self.assertFalse(self.settings.runtime_file.exists())
        token = read_token(self.settings.token_file)
        log.seek(0)
        self.assertNotIn(token, log.read() + result.stdout + result.stderr + schema.stdout)

    def test_duplicate_data_directory_and_port_conflicts_have_actionable_errors(self):
        self.start_server()
        duplicate = self.cli("start", extra=("--port", str(free_port())))
        self.assertEqual(duplicate.returncode, 1)
        self.assertIn("SERVICE_ALREADY_RUNNING", duplicate.stderr)
        conflict = self.cli(
            "start", data_dir=self.root / "other state", extra=("--port", str(self.settings.port))
        )
        self.assertEqual(conflict.returncode, 1)
        self.assertIn("PORT_IN_USE", conflict.stderr)
        self.assertEqual(self.cli("health").returncode, 0)

    def test_public_health_does_not_need_token_and_proxy_environment_is_ignored(self):
        self.start_server()
        token = self.settings.token_file
        saved = token.with_name("saved.token")
        token.rename(saved)
        try:
            self.environment.update(
                HTTP_PROXY="http://192.0.2.1:9", HTTPS_PROXY="http://192.0.2.1:9"
            )
            result = self.cli("health", extra=("--public",))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "ready")
            self.assertEqual(self.cli("health").returncode, 1)
        finally:
            saved.rename(token)

    def test_crash_releases_lock_and_restart_invalidates_sessions_but_keeps_local_token(self):
        process, _ = self.start_server()
        old_instance = read_runtime(self.settings)["instance_id"]
        token = read_token(self.settings.token_file)
        with httpx2.Client(base_url=self.settings.origin, trust_env=False) as browser:
            created = browser.post(
                "/api/v1/session", json={"token": token}, headers={"Origin": self.settings.origin}
            )
            self.assertEqual(created.status_code, 201)
            process.kill()
            process.wait(timeout=5)
            self.assertTrue(self.settings.runtime_file.exists())
            self.start_server()
            self.assertNotEqual(read_runtime(self.settings)["instance_id"], old_instance)
            self.assertEqual(read_token(self.settings.token_file), token)
            response = browser.get("/api/v1/status", headers={"Origin": self.settings.origin})
            self.assertEqual(response.status_code, 401)
        self.assertEqual(self.cli("health").returncode, 0)

    def test_unavailable_service_and_invalid_port_fail_without_creating_state(self):
        result = self.cli("health", extra=("--port", str(self.settings.port)))
        self.assertEqual(result.returncode, 1)
        self.assertIn("SERVICE_UNAVAILABLE", result.stderr)
        invalid = self.cli("start", extra=("--port", "0"))
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("INVALID_CONFIG", invalid.stderr)
        self.assertFalse(self.settings.data_dir.exists())

    def test_repository_cli_registration_scopes_restart_removal_and_offline_backup(self):
        root = make_repository(self.root / "repo with spaces")
        (root / "new file.py").write_text("extra = 3\n")
        process, _ = self.start_server()
        registered = self.cli("repositories", extra=("register", str(root), "--trust"))
        self.assertEqual(registered.returncode, 0, registered.stderr)
        identifier = json.loads(registered.stdout)["id"]
        shown = self.cli("repositories", extra=("show", identifier))
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(json.loads(shown.stdout)["id"], identifier)
        cleared = self.cli("repositories", extra=("select", "--clear"))
        self.assertEqual(cleared.returncode, 0, cleared.stderr)
        self.assertIsNone(json.loads(cleared.stdout)["repository"])
        selected = self.cli("repositories", extra=("select", identifier))
        self.assertEqual(selected.returncode, 0, selected.stderr)
        active = self.cli("repositories", extra=("active",))
        self.assertEqual(json.loads(active.stdout)["repository"]["id"], identifier)
        changes = self.cli("repositories", extra=("changes", identifier))
        self.assertEqual(changes.returncode, 0, changes.stderr)
        self.assertNotIn("after", json.loads(changes.stdout)["files"][0])
        diff = self.cli("repositories", extra=("diff", identifier, "--scope", "staged"))
        self.assertEqual(diff.returncode, 0, diff.stderr)
        self.assertEqual(json.loads(diff.stdout)["files"][0]["after"], "value = 1\n")
        untracked = self.cli(
            "repositories",
            extra=("diff", identifier, "--scope", "untracked", "--path", "new file.py"),
        )
        self.assertEqual(untracked.returncode, 0, untracked.stderr)
        self.assertEqual(json.loads(untracked.stdout)["files"][0]["after"], "extra = 3\n")
        self.assertEqual(self.cli("backup").returncode, 1)
        self.assertEqual(self.cli("stop").returncode, 0)
        process.wait(timeout=5)
        backup = self.cli("backup")
        self.assertEqual(backup.returncode, 0, backup.stderr)
        self.assertTrue(Path(json.loads(backup.stdout)["backup"]).is_file())
        self.start_server()
        listing = self.cli("repositories", extra=("list",))
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertEqual(json.loads(listing.stdout)["items"][0]["id"], identifier)
        removed = self.cli("repositories", extra=("remove", identifier))
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(json.loads(removed.stdout)["files_deleted"])
        self.assertEqual((root / "sample.py").read_text(), "value = 2\n")
        self.assertEqual(git(root, "show", ":sample.py"), b"value = 1\n")
