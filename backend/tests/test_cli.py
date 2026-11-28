import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx2

from codetrace_backend.client import LocalClient
from codetrace_backend.config import Settings
from codetrace_backend.errors import ServiceError
from codetrace_backend.files import read_token
from codetrace_backend.runtime import read_runtime


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class CliIntegrationTests(unittest.TestCase):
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
                "--data-dir",
                str(data_dir or self.settings.data_dir),
                *extra,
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
