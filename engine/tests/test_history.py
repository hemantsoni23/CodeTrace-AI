import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from codetrace.repository import Repository


class CommittedHistoryTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[2]
        if not (source / ".git").exists():
            self.skipTest("This committed-history fixture needs a source checkout")
        self.root = (
            Path(self.enterContext(tempfile.TemporaryDirectory(prefix="codetrace-head-")))
            / "workspace"
        )
        self.environment = {
            key: value for key, value in os.environ.items() if not key.startswith("GIT_")
        }
        self.environment.update(
            GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0"
        )
        self.command(
            "clone",
            "--quiet",
            "--no-hardlinks",
            "--no-checkout",
            "--template=",
            "--",
            str(source),
            str(self.root),
        )
        self.git("reset", "--hard", "HEAD")
        self.head = self.git("rev-parse", "HEAD").decode().strip()
        self.path = "engine/src/codetrace/errors.py"
        self.original = (self.root / self.path).read_text()

    def command(self, *args):
        return subprocess.run(
            ["git", "-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false", *args],
            env=self.environment,
            check=True,
            capture_output=True,
            timeout=15,
        ).stdout

    def git(self, *args):
        return self.command("-C", str(self.root), *args)

    def test_existing_head_staged_and_unstaged_views_have_distinct_authorized_inputs(self):
        staged = self.original + "\nrelease_fixture = 1\n"
        saved = self.original + "\nrelease_fixture = 2\n"
        (self.root / self.path).write_text(staged)
        self.git("add", "--", self.path)
        (self.root / self.path).write_text(saved)
        repository = Repository(self.root)
        a, b = repository.collect("staged"), repository.collect("unstaged")
        self.assertEqual(len(a.changes), 1)
        self.assertEqual(len(b.changes), 1)
        self.assertEqual(a.base_ref, self.head)
        self.assertEqual(a.changes[0].before, self.original)
        self.assertEqual(a.changes[0].after, staged)
        self.assertEqual(b.changes[0].before, staged)
        self.assertEqual(b.changes[0].after, saved)
        self.assertNotEqual(a.snapshot_hash, b.snapshot_hash)
        self.assertEqual(self.git("rev-parse", "HEAD").decode().strip(), self.head)

    def test_committed_rename_and_deletion_preserve_original_paths_and_lines(self):
        renamed = "engine/src/codetrace/renamed errors.py"
        self.git("mv", "--", self.path, renamed)
        changes = Repository(self.root).collect("staged").changes
        self.assertEqual(len(changes), 1)
        self.assertEqual(
            (changes[0].status, changes[0].path, changes[0].old_path), ("R", renamed, self.path)
        )
        self.assertEqual(changes[0].before, self.original)
        self.assertEqual(changes[0].after, self.original)
        self.git("rm", "-f", "--", renamed)
        deleted = Repository(self.root).collect("staged").changes
        self.assertEqual((deleted[0].status, deleted[0].path), ("D", self.path))
        self.assertEqual(deleted[0].before, self.original)
        self.assertEqual(deleted[0].after, "")
        self.assertFalse(deleted[0].added_lines)
        self.assertEqual(self.git("rev-parse", "HEAD").decode().strip(), self.head)
