import json
import unittest
from unittest.mock import patch

import test_reviews

from codetrace_backend.provenance.codex import CodexHookInput, inspect_hook


def hook(root="/tmp/example", **changes):
    value = dict(
        hook_event_name="PostToolUse",
        session_id="private-session",
        turn_id="private-turn",
        tool_use_id="private-tool",
        cwd=str(root),
        tool_name="apply_patch",
        tool_input={
            "command": "*** Begin Patch\n*** Update File: sample.py\n@@\n-secret_source = 1\n+secret_source = 2\n*** End Patch"
        },
        tool_response={"output": "private raw tool output", "exit_code": 0},
        transcript_path="/private/do-not-read.jsonl",
    )
    value.update(changes)
    return value


class HookInspectorTests(unittest.TestCase):
    def test_examples_report_only_hints_and_hashes_without_success_or_authorship_inference(self):
        value = inspect_hook(
            "11111111-1111-4111-8111-111111111111", CodexHookInput.model_validate(hook())
        ).model_dump(mode="json")
        self.assertEqual(value["status"], "recognized_format")
        self.assertEqual(value["candidates"], [dict(path="sample.py", operation_hint="update")])
        self.assertFalse(value["capture_verified"])
        self.assertEqual(value["source_attribution"], "unknown")
        self.assertIsNone(value["supplied_model_name"])
        for secret in (
            "private-session",
            "private-turn",
            "private-tool",
            "secret_source",
            "private raw tool output",
            "/private/do-not-read.jsonl",
            "/tmp/example",
        ):
            self.assertNotIn(secret, json.dumps(value))
        event = CodexHookInput.model_validate(
            hook(model="unverified-model", tool_response={"exit_code": 1})
        )
        self.assertEqual(
            inspect_hook(value["repository_id"], event).supplied_model_name, "unverified-model"
        )
        self.assertFalse(inspect_hook(value["repository_id"], event).capture_verified)

    def test_pre_post_correlate_without_persisting_raw_ids_and_missing_result_is_not_success(self):
        pre = hook(hook_event_name="PreToolUse")
        pre.pop("tool_response")
        left = inspect_hook(
            "11111111-1111-4111-8111-111111111111", CodexHookInput.model_validate(pre)
        )
        right = inspect_hook(str(left.repository_id), CodexHookInput.model_validate(hook()))
        self.assertEqual(left.invocation_id_hash, right.invocation_id_hash)
        self.assertEqual(left.session_id_hash, right.session_id_hash)
        self.assertFalse(left.has_tool_response)
        self.assertTrue(right.has_tool_response)
        self.assertEqual(len(left.session_id_hash), 64)

    def test_shell_mcp_and_direct_write_tools_never_execute_or_create_file_hints(self):
        with patch(
            "subprocess.run", side_effect=AssertionError("Inspector must not execute tools")
        ):
            for name in (
                "Bash",
                "exec_command",
                "mcp__filesystem__write_file",
                "Write",
                "functions.apply_patch",
            ):
                event = CodexHookInput.model_validate(hook(tool_name=name))
                result = inspect_hook("11111111-1111-4111-8111-111111111111", event)
                self.assertEqual(result.status, "unsupported_tool")
                self.assertEqual(result.candidates, [])

    def test_unsafe_paths_moves_dedup_limits_and_invalid_unicode_remain_unverified(self):
        command = (
            "*** Begin Patch\n"
            + "\n".join(
                "*** Update File: " + value
                for value in [
                    "../outside.py",
                    "/absolute.py",
                    ".git/private.py",
                    "a//b.py",
                    "ignored.txt",
                    "\ud800.py",
                    "sample.py",
                    "sample.py",
                ]
            )
            + "\n*** Move to: moved.py\n*** End Patch"
        )
        result = inspect_hook(
            "11111111-1111-4111-8111-111111111111",
            CodexHookInput.model_validate(hook(tool_input={"command": command})),
        )
        self.assertEqual(result.status, "no_candidate_paths")
        command = command.replace("*** Update File: \ud800.py\n", "")
        result = inspect_hook(
            str(result.repository_id),
            CodexHookInput.model_validate(hook(tool_input={"command": command})),
        )
        self.assertEqual(result.status, "partial")
        self.assertEqual(
            [(value.path, value.operation_hint) for value in result.candidates],
            [("sample.py", "update"), ("moved.py", "move")],
        )
        command = (
            "*** Begin Patch\n"
            + "\n".join(f"*** Add File: file{i}.py" for i in range(25))
            + "\n*** End Patch"
        )
        result = inspect_hook(
            str(result.repository_id),
            CodexHookInput.model_validate(hook(tool_input={"command": command})),
        )
        self.assertEqual(len(result.candidates), 20)
        self.assertEqual(result.status, "partial")
        for command in ("not a patch", "x" * 16385, None):
            result = inspect_hook(
                str(result.repository_id),
                CodexHookInput.model_validate(hook(tool_input={"command": command})),
            )
            self.assertEqual(result.status, "no_candidate_paths")


class HookInspectionApiTests(unittest.TestCase):
    setUp = test_reviews.ReviewApiTests.setUp

    @property
    def endpoint(self):
        return f"/api/v1/repositories/{self.repository['id']}/provenance/codex/inspect"

    def test_capability_assessment_is_authenticated_dated_and_never_probes_runtime(self):
        with patch("subprocess.run", side_effect=AssertionError("No runtime probing")):
            response = self.client.get("/api/v1/provenance/adapters")
        self.assertEqual(response.status_code, 200)
        item = response.json()["items"][0]
        self.assertFalse(item["supported"])
        self.assertFalse(item["enabled"])
        self.assertEqual(item["runtime_detection"], "not_performed")
        self.assertEqual(item["reviewed_at"], "2026-12-01")
        self.client.headers.clear()
        self.assertEqual(self.client.get("/api/v1/provenance/adapters").status_code, 401)

    def test_inspection_never_reads_candidate_source_or_persists_events_labels_or_jobs(self):
        source = (self.repo / "sample.py").read_bytes()
        with (
            patch.object(
                self.worker.repositories, "snapshot", side_effect=AssertionError("No snapshots")
            ),
            patch(
                "codetrace_backend.provenance.store.ProvenanceStore.record_fixture",
                side_effect=AssertionError("No event insertion"),
            ),
        ):
            response = self.client.post(
                self.endpoint, json={"event": hook(self.repository["root"])}
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["input_origin"], "supplied_example")
        self.assertEqual(response.json()["source_attribution"], "unknown")
        self.assertEqual((self.repo / "sample.py").read_bytes(), source)
        with self.settings.database_file.open("rb") as file:
            self.assertNotIn(b"private-session", file.read())
        with self.worker.store.database.connection() as connection:
            for table in ("provenance_labels", "provenance_events", "jobs", "index_jobs"):
                self.assertEqual(
                    connection.execute("SELECT count(*) FROM " + table).fetchone()[0], 0
                )

    def test_root_binding_missing_repository_invalid_metadata_and_payload_limits(self):
        response = self.client.post(self.endpoint, json={"event": hook("/another/root")})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "HOOK_WORKSPACE_MISMATCH")
        for change in (
            {"hook_event_name": "SessionStart"},
            {"session_id": ""},
            {"model": "\ud800"},
            {"tool_input": "raw command"},
        ):
            response = self.client.post(
                self.endpoint,
                content=json.dumps({"event": hook(self.repository["root"], **change)}),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("private-session", response.text)
        response = self.client.post(
            self.endpoint,
            content=json.dumps({"event": hook(self.repository["root"], tool_response="x" * 70000)}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertEqual(
            self.client.post(
                self.endpoint.replace(
                    self.repository["id"], "11111111-1111-4111-8111-111111111111"
                ),
                json={"event": hook(self.repository["root"])},
            ).status_code,
            404,
        )

    def test_cookie_inspection_requires_origin_and_csrf_and_root_replacement_is_refused(self):
        self.client.headers.clear()
        event = {"event": hook(self.repository["root"])}
        self.assertEqual(self.client.post(self.endpoint, json=event).status_code, 401)
        signed = self.client.post(
            "/api/v1/session",
            json={"token": test_reviews.TOKEN},
            headers={"Origin": self.settings.origin},
        )
        self.assertEqual(
            self.client.post(
                self.endpoint, json=event, headers={"Origin": self.settings.origin}
            ).status_code,
            403,
        )
        headers = {"Origin": self.settings.origin, "X-CSRF-Token": signed.json()["csrf_token"]}
        self.assertEqual(
            self.client.post(self.endpoint, json=event, headers=headers).status_code, 200
        )
        self.repo.rename(self.repo.with_name("moved-repository"))
        self.repo.mkdir()
        self.assertEqual(
            self.client.post(self.endpoint, json=event, headers=headers).status_code, 409
        )


class HookInspectionCliTests(unittest.TestCase):
    from test_cli import CliIntegrationTests

    setUp = CliIntegrationTests.setUp
    cli = CliIntegrationTests.cli
    start_server = CliIntegrationTests.start_server

    def test_actual_cli_capabilities_bounded_explicit_example_and_safe_failure(self):
        from repo_fixtures import make_repository

        self.start_server()
        repo = make_repository(self.root / "repo")
        registered = self.cli("repositories", extra=("register", str(repo), "--trust"))
        identifier = json.loads(registered.stdout)["id"]
        assessment = self.cli("provenance", extra=("adapters",))
        self.assertEqual(assessment.returncode, 0, assessment.stderr)
        self.assertFalse(json.loads(assessment.stdout)["items"][0]["enabled"])
        event_file = self.root / "example.json"
        event_file.write_text(json.dumps(hook(repo.resolve())))
        args = ("codex-inspect", identifier, "--event-file", str(event_file))
        response = self.cli("provenance", extra=args)
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(json.loads(response.stdout)["status"], "recognized_format")
        self.assertNotIn("secret_source", response.stdout)
        event_file.write_text("{" + "x" * 16384)
        large = self.cli("provenance", extra=args)
        self.assertEqual(large.returncode, 1)
        self.assertIn("HOOK_EXAMPLE_TOO_LARGE", large.stderr)
        event_file.write_text("invalid private example")
        invalid = self.cli("provenance", extra=args)
        self.assertIn("INVALID_HOOK_EXAMPLE", invalid.stderr)
        self.assertNotIn("private example", invalid.stderr)
