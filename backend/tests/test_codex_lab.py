import hashlib
import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from codetrace_backend.errors import ServiceError
from codetrace_backend.provenance import codex_lab as lab


def event(workspace, phase="PreToolUse", identity="call-1", **extra):
    value = dict(
        hook_event_name=phase,
        cwd=str(workspace),
        session_id="private-session",
        turn_id="private-turn",
        tool_use_id=identity,
        tool_name="apply_patch",
        tool_input={"command": "do not execute this private command"},
        transcript_path="/private/do-not-open.jsonl",
    )
    if phase == "PostToolUse":
        value["tool_response"] = {"output": "private response", "exit_code": 1}
    value.update(extra)
    return json.dumps(value).encode()


class CodexLabTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory(prefix="codetrace lab test "))
        self.root = Path(temporary).resolve() / "lab 'quoted' space"
        self.prepared = lab.prepare(self.root)
        self.workspace = self.root / "workspace"

    def observe(self, phase="PreToolUse", identity="call-1", **extra):
        lab.collect(self.root, event(self.workspace, phase, identity, **extra))

    def pair(self, identity="call-1", **extra):
        self.observe(identity=identity, **extra)
        self.observe("PostToolUse", identity, **extra)

    def test_prepare_is_inactive_private_and_command_is_quoted_without_trust_bypass(self):
        self.assertFalse(self.prepared["active_configuration_written"])
        self.assertFalse((self.workspace / ".codex").exists())
        config = json.loads((self.root / "proposed-hooks.json").read_text())
        for phase in ("PreToolUse", "PostToolUse"):
            group = config["hooks"][phase][0]
            self.assertEqual(group["matcher"], lab.MATCHER)
            handler = group["hooks"][0]
            self.assertEqual(handler["timeout"], 5)
            self.assertNotIn("async", handler)
            command = shlex.split(handler["command"])
            self.assertEqual(command[1:], ["-m", lab.MODULE, "collect", "--lab", str(self.root)])
            self.assertNotIn("bypass", handler["command"])
        for path in self.root.rglob("*"):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600)
        with self.assertRaises(FileExistsError):
            lab.prepare(self.root)
        self.assertEqual((self.workspace / "sample.py").read_text(), "value = 1\n")
        git_parent = self.root.parent / "existing-repository"
        (git_parent / ".git").mkdir(parents=True)
        with self.assertRaises(ServiceError):
            lab.prepare(git_parent / "child")
        with self.assertRaises(ServiceError):
            lab.prepare(Path.cwd() / "must-not-create-lab")

    def test_changed_hashes_are_not_success_authorship_or_retained_raw_input(self):
        with patch("subprocess.run", side_effect=AssertionError("No execution")):
            self.observe()
            (self.workspace / "sample.py").write_text("private_source = 2\n")
            self.observe("PostToolUse")
        result = lab.report(self.root)
        self.assertEqual(result["pairs"][0]["status"], "fingerprint_changed")
        self.assertEqual(result["source_attribution"], "unknown")
        self.assertFalse(result["capture_verified"])
        self.assertFalse(result["capture_supported"])
        pre, post = result["pairs"][0]["pre"], result["pairs"][0]["post"]
        self.assertEqual(pre["file"]["sha256"], hashlib.sha256(b"value = 1\n").hexdigest())
        self.assertEqual(
            post["file"]["sha256"], hashlib.sha256(b"private_source = 2\n").hexdigest()
        )
        self.assertIsNone(post["supplied_model_name"])
        self.assertTrue(post["has_tool_response"])
        retained = (self.root / "observations.sqlite3").read_bytes() + json.dumps(result).encode()
        for secret in (
            b"private-session",
            b"private-turn",
            b"call-1",
            b"private_source",
            b"private command",
            b"private response",
            b"do-not-open",
        ):
            self.assertNotIn(secret, retained)
        (self.workspace / "sample.py").write_text("manual = 3\n")
        later = lab.report(self.root)
        self.assertEqual(later["pairs"], result["pairs"])
        self.assertNotEqual(later["current_file"], post["file"])

    def test_shell_and_mcp_observe_only_watched_file_without_parsing_or_running_commands(self):
        for index, tool in enumerate(("Bash", "mcp__editor__write")):
            self.pair(str(index), tool_name=tool, model="supplied-model")
        result = lab.report(self.root)
        self.assertEqual([v["status"] for v in result["pairs"]], ["fingerprint_unchanged"] * 2)
        self.assertEqual(result["pairs"][1]["post"]["supplied_model_name"], "supplied-model")
        self.assertEqual((self.workspace / "sample.py").read_text(), "value = 1\n")
        self.assertFalse((self.root / "backend.sqlite3").exists())

    def test_bad_input_wrong_workspace_and_unsupported_tool_do_not_read_source_or_echo(self):
        with patch.object(lab, "file_snapshot", side_effect=AssertionError("No source read")):
            for encoded in (
                b"private invalid json",
                b"x" * (lab.MAX_INPUT + 1),
                b"\xff",
                b"[]",
                b"[" * 2000,
            ):
                lab.collect(self.root, encoded)
            self.observe(cwd="/private/wrong-workspace")
            self.observe(tool_name="unknown_editor_tool")
            self.observe(model="\ud800")
        result = lab.report(self.root)
        self.assertEqual(result["observations"], [])
        self.assertEqual(
            result["diagnostics"],
            {"invalid_or_oversized_input": 6, "workspace_mismatch": 1, "unsupported_tool": 1},
        )
        self.assertNotIn(b"private invalid json", (self.root / "observations.sqlite3").read_bytes())

    def test_incomplete_out_of_order_duplicate_and_model_mismatch_are_not_clean_pairs(self):
        cases = [
            ("incomplete", [("PreToolUse", {})], "incomplete"),
            ("reversed", [("PostToolUse", {}), ("PreToolUse", {})], "ambiguous"),
            (
                "duplicate",
                [("PreToolUse", {}), ("PreToolUse", {}), ("PostToolUse", {})],
                "ambiguous",
            ),
            (
                "model",
                [("PreToolUse", {"model": "a"}), ("PostToolUse", {"model": "b"})],
                "ambiguous",
            ),
            ("tool", [("PreToolUse", {}), ("PostToolUse", {"tool_name": "Bash"})], "ambiguous"),
        ]
        for name, phases, expected in cases:
            with self.subTest(name=name):
                root = self.root / name
                lab.prepare(root)
                for phase, fields in phases:
                    lab.collect(root, event(root / "workspace", phase, **fields))
                result = lab.report(root)
                self.assertEqual(result["pairs"][0]["status"], expected)
                if name == "duplicate":
                    self.assertEqual(result["diagnostics"], {"duplicate_phase": 1})

    def test_directory_identity_and_changed_read_are_refused_without_a_hash(self):
        manifest = json.loads((self.root / "lab.json").read_text())
        wrong = lab.file_snapshot(self.workspace, [0, 0])
        self.assertEqual(wrong, {"status": "unsafe", "sha256": None})
        original = os.stat

        def changed(path, **kwargs):
            info = original(path, **kwargs)
            if path == "sample.py":
                from types import SimpleNamespace

                return SimpleNamespace(
                    st_dev=info.st_dev,
                    st_ino=info.st_ino + 1,
                    st_size=info.st_size,
                    st_mtime_ns=info.st_mtime_ns,
                    st_ctime_ns=info.st_ctime_ns,
                )
            return info

        with patch.object(lab.os, "stat", side_effect=changed):
            value = lab.file_snapshot(self.workspace, manifest["workspace_identity"])
        self.assertEqual(value, {"status": "changed_during_read", "sha256": None})

    def test_overlaps_are_ambiguous_and_later_nonoverlapping_pair_is_usable(self):
        self.observe(identity="one")
        self.observe(identity="two")
        self.observe("PostToolUse", "one")
        self.observe("PostToolUse", "two")
        self.pair("three")
        self.assertEqual(
            [v["status"] for v in lab.report(self.root)["pairs"]],
            ["ambiguous", "ambiguous", "fingerprint_unchanged"],
        )

    def test_missing_unsafe_large_and_non_utf8_file_states_have_no_source_hash(self):
        watched = self.workspace / "sample.py"
        watched.unlink()
        self.pair("missing")
        outside = self.root / "outside.py"
        outside.write_text("private outside source")
        watched.symlink_to(outside)
        self.pair("symlink")
        watched.unlink()
        os.link(outside, watched)
        self.pair("hardlink")
        watched.unlink()
        os.mkfifo(watched)
        self.pair("fifo")
        watched.unlink()
        watched.write_bytes(b"x" * (lab.MAX_FILE + 1))
        self.pair("oversized")
        watched.write_bytes(b"\xff")
        self.pair("encoding")
        result = lab.report(self.root)
        self.assertEqual(result["pairs"][0]["status"], "fingerprint_unchanged")
        self.assertTrue(all(v["status"] == "file_unavailable" for v in result["pairs"][1:]))
        self.assertTrue(all(v["file"]["sha256"] is None for v in result["observations"]))
        self.assertNotIn("private outside source", json.dumps(result))

    def test_replaced_workspace_and_nonprivate_or_symlinked_lab_state_are_refused(self):
        self.workspace.rename(self.root / "previous")
        self.workspace.mkdir(mode=0o700)
        with self.assertRaises(ServiceError):
            lab.report(self.root)
        self.workspace.rmdir()
        (self.root / "previous").rename(self.workspace)
        for name in ("lab.json", "observations.sqlite3"):
            path = self.root / name
            path.chmod(0o644)
            with self.assertRaises(ServiceError):
                lab.report(self.root)
            path.chmod(0o600)
            backup = path.with_suffix(".backup")
            path.rename(backup)
            path.symlink_to(backup)
            with self.assertRaises(ServiceError):
                lab.report(self.root)
            path.unlink()
            backup.rename(path)
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ServiceError):
            lab.report(alias)

    def test_event_limit_preserves_old_observations_and_records_a_fixed_diagnostic(self):
        for index in range(lab.MAX_EVENTS // 2):
            self.pair(str(index))
        self.observe(identity="too-many")
        result = lab.report(self.root)
        self.assertEqual(len(result["observations"]), lab.MAX_EVENTS)
        self.assertEqual(result["diagnostics"], {"event_limit": 1})
        self.assertEqual(len(result["pairs"]), lab.MAX_EVENTS // 2)

    def test_cli_generated_command_is_quiet_and_fail_open_and_report_is_explicit(self):
        config = json.loads((self.root / "proposed-hooks.json").read_text())
        command = shlex.split(config["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        for encoded in (event(self.workspace), b"private invalid input"):
            result = subprocess.run(command, input=encoded, capture_output=True, timeout=8)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        missing = subprocess.run(
            [sys.executable, "-m", lab.MODULE, "collect", "--lab", str(self.root / "absent")],
            input=b"{}",
            capture_output=True,
            timeout=8,
        )
        self.assertEqual((missing.returncode, missing.stdout, missing.stderr), (0, b"", b""))
        result = subprocess.run(
            [sys.executable, "-m", lab.MODULE, "report", "--lab", str(self.root)],
            capture_output=True,
            timeout=8,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout)["diagnostics"], {"invalid_or_oversized_input": 1}
        )
        self.assertFalse((self.workspace / ".codex").exists())
        manifest_path = self.root / "lab.json"
        manifest = json.loads(manifest_path.read_text())
        del manifest["workspace_id"]
        manifest_path.write_text(json.dumps(manifest))
        broken = subprocess.run(command, input=b"{}", capture_output=True, timeout=8)
        self.assertEqual((broken.returncode, broken.stdout, broken.stderr), (0, b"", b""))

    def test_concurrent_collectors_preserve_observations_without_raw_input(self):
        def run(index):
            return subprocess.run(
                [sys.executable, "-m", lab.MODULE, "collect", "--lab", str(self.root)],
                input=event(self.workspace, identity=f"parallel-{index}"),
                capture_output=True,
                timeout=8,
            )

        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(run, range(8)))
        self.assertTrue(all((v.returncode, v.stdout, v.stderr) == (0, b"", b"") for v in results))
        report = lab.report(self.root)
        self.assertEqual(len(report["observations"]), 8)
        self.assertTrue(all(v["status"] == "incomplete" for v in report["pairs"]))
