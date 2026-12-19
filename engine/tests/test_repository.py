import os
import subprocess
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from support import SyntheticRepository

from codetrace.errors import ReviewError
from codetrace.models import MAX_CONTEXT_BYTES, MAX_FILE_BYTES
from codetrace.repository import Repository


class RepositoryTests(unittest.TestCase):
    def test_cooperative_cancellation_stops_before_another_git_command(self):
        def cancelled():
            raise RuntimeError("cancelled inspection")
        self.repository.check_cancel = cancelled
        with patch("codetrace.repository.subprocess.run") as process:
            with self.assertRaisesRegex(RuntimeError, "cancelled inspection"):
                self.repository.collect("unstaged")
        process.assert_not_called()

    def setUp(self):
        self.fixture = SyntheticRepository()
        self.addCleanup(self.fixture.close)
        self.fixture.baseline()
        self.repository = Repository(self.fixture.root)

    def test_staged_and_unstaged_overlap_use_different_snapshots(self):
        self.fixture.write("sample.py", "value = 2\n")
        staged = self.repository.collect("staged")
        unstaged = self.repository.collect("unstaged")
        self.assertEqual(staged.changes[0].before, "")
        self.assertEqual(staged.changes[0].after, "value = 1\n")
        self.assertEqual(unstaged.changes[0].before, "value = 1\n")
        self.assertEqual(unstaged.changes[0].after, "value = 2\n")
        self.assertIsNone(staged.base_ref)
        self.assertNotEqual(staged.snapshot_hash, unstaged.snapshot_hash)

    def test_spaces_newlines_unicode_and_no_final_newline(self):
        for name in ["has space.py", "has\nnewline.py", "naïve.py", "-option.py", "literal[1].py"]:
            self.fixture.baseline(name, "value = 1")
            self.fixture.write(name, "value = 2")
        changes = self.repository.collect("unstaged").changes
        self.assertEqual(len(changes), 5)
        self.assertTrue(all(c.added_lines == [1] and not c.skip_reason for c in changes))

    def test_untracked_requires_explicit_opt_in_and_ignored_files_are_rejected(self):
        self.fixture.write("new.py", "value = 2\n")
        self.fixture.write(".gitignore", "ignored.py\n")
        self.fixture.write("ignored.py", "value = 3\n")
        self.assertFalse(self.repository.collect("unstaged").changes)
        self.assertIn("new.py", self.repository.untracked())
        self.assertNotIn("ignored.py", self.repository.untracked())
        self.assertEqual(self.repository.collect("untracked", ["new.py"]).changes[0].after, "value = 2\n")
        with self.assertRaises(ReviewError):
            self.repository.collect("untracked", ["ignored.py"])
        with self.assertRaises(ReviewError):
            self.repository.collect("untracked")

    def test_deleted_file_preserves_old_coordinates(self):
        (self.fixture.root / "sample.py").unlink()
        change = self.repository.collect("unstaged").changes[0]
        self.assertEqual(change.status, "D")
        self.assertEqual(change.removed_lines, [1])
        self.assertFalse(change.added_lines)

    def test_binary_and_unsupported_are_visible_skips(self):
        self.fixture.write("sample.py", "value = '\0'\n")
        self.fixture.baseline("readme.txt", "old")
        self.fixture.write("readme.txt", "new")
        changes = self.repository.collect("unstaged").changes
        self.assertTrue(all(c.skip_reason for c in changes))
        self.assertFalse(any(c.after for c in changes))

    def test_exclusions_are_applied_before_reading_source(self):
        self.fixture.baseline("secrets.py")
        self.fixture.write("secrets.py", "password = 'synthetic'\n")
        change = self.repository.collect("unstaged").changes[0]
        self.assertIn("Excluded", change.skip_reason)
        self.assertEqual(change.before, "")

    def test_symlinks_and_traversal_cannot_escape_workspace(self):
        (self.fixture.root / "sample.py").unlink()
        (self.fixture.root / "sample.py").symlink_to(Path(__file__))
        self.assertTrue(self.repository.collect("unstaged").changes[0].skip_reason)
        for path in ["../outside.py", "/tmp/outside.py", ".git/config", "sample.py"]:
            with self.assertRaises(ReviewError):
                self.repository.safe_path(path)

    def test_parent_symlink_is_rejected_even_when_target_is_inside(self):
        (self.fixture.root / "folder").mkdir()
        (self.fixture.root / "link").symlink_to(self.fixture.root / "folder")
        with self.assertRaises(ReviewError):
            self.repository.safe_path("link/missing.py")

    def test_oversized_content_is_not_included(self):
        self.fixture.write("sample.py", "#" * (MAX_FILE_BYTES + 1))
        change = self.repository.collect("unstaged").changes[0]
        self.assertIn("512 KiB", change.skip_reason)
        self.assertEqual(change.after, "")

    def test_total_context_budget_is_visible(self):
        self.fixture.write("sample.py", "#" * (MAX_CONTEXT_BYTES + 1))
        self.assertIn("200 KiB", self.repository.collect("unstaged").changes[0].skip_reason)

    def test_snapshot_hash_changes_with_content(self):
        self.fixture.write("sample.py", "value = 2\n")
        first = self.repository.collect("unstaged").snapshot_hash
        self.fixture.write("sample.py", "value = 3\n")
        self.assertNotEqual(first, self.repository.collect("unstaged").snapshot_hash)

    def test_external_diff_and_textconv_are_not_executed(self):
        self.fixture.git("config", "diff.python.command", "/definitely-not-a-command")
        self.fixture.git("config", "diff.python.textconv", "/definitely-not-a-command")
        self.fixture.write(".gitattributes", "*.py diff=python\n")
        self.fixture.write("sample.py", "value = 2\n")
        with patch.dict(os.environ, {"GIT_NO_LAZY_FETCH": "0"}), patch(
            "codetrace.repository.subprocess.run", wraps=subprocess.run
        ) as commands:
            self.assertEqual(self.repository.collect("unstaged").changes[0].after, "value = 2\n")
        self.assertTrue(all(call.kwargs["env"]["GIT_NO_LAZY_FETCH"] == "1" for call in commands.call_args_list))

    def test_rename_metadata_uses_nul_delimited_paths(self):
        raw = b":100644 100644 " + b"a" * 40 + b" " + b"b" * 40 + b" R100\0old name.py\0new name.py\0"
        with patch.object(self.repository, "git", return_value=raw):
            entry = self.repository._entries("staged", [])[0]
        self.assertEqual(entry[:3], ("R", "new name.py", "old name.py"))

    def test_conflict_is_skipped(self):
        entry = ("U", "sample.py", None, "100644", "100644", "0", "0")
        with patch.object(self.repository, "_entries", return_value=[entry]):
            self.assertIn("conflicts", self.repository.collect("unstaged").changes[0].skip_reason)

    def test_subfolder_requires_repository_root(self):
        folder = self.fixture.root / "subfolder"
        folder.mkdir()
        with self.assertRaisesRegex(ReviewError, "repository root"):
            Repository(folder)

    def test_missing_git_has_actionable_error(self):
        with patch("codetrace.repository.subprocess.run", side_effect=FileNotFoundError):
            with self.assertRaises(ReviewError) as caught:
                Repository(self.fixture.root)
        self.assertEqual(caught.exception.code, "GIT_UNAVAILABLE")

    def test_non_repository_has_actionable_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ReviewError) as caught:
                Repository(Path(directory))
        self.assertEqual(caught.exception.code, "NOT_A_REPOSITORY")

    def test_metadata_failures_are_not_reported_as_detached_or_unborn(self):
        with patch("codetrace.repository.subprocess.run", return_value=CompletedProcess([], 128)):
            for method in (self.repository.inspect, self.repository.head):
                with self.assertRaises(ReviewError) as caught:
                    method()
                self.assertEqual(caught.exception.code, "GIT_ERROR")

    def test_expected_missing_reference_exit_is_distinct_from_git_failure(self):
        with patch("codetrace.repository.subprocess.run", return_value=CompletedProcess([], 1)):
            self.assertEqual(self.repository.inspect()["branch"], "Detached HEAD")
            self.assertIsNone(self.repository.head())
            with self.assertRaises(ReviewError):
                self.repository.git("rev-parse", "--show-toplevel")
