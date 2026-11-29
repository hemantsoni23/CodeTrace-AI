import difflib
import fnmatch
import os
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from .errors import ReviewError
from .models import Change, CollectionLimits, Snapshot, fingerprint

DEFAULT_EXCLUSIONS = (
    ".env*", "*.pem", "*.key", "*credentials*", "*secret*", ".git", ".venv",
    "venv", "node_modules", "__pycache__", "build", "dist", "vendor", ".aws",
)


class Repository:
    def __init__(self, root: Path, exclusions: list[str] | None = None,
                 limits: CollectionLimits | None = None, check_cancel: Callable[[], None] | None = None):
        self.check_cancel = check_cancel or (lambda: None)
        self.root = root.resolve(strict=True)
        self.exclusions = (*DEFAULT_EXCLUSIONS, *(exclusions or []))
        self.limits = limits or CollectionLimits()
        try:
            discovered = os.fsdecode(self.git("rev-parse", "--show-toplevel")).removesuffix("\n")
        except ReviewError as exc:
            if exc.code == "GIT_ERROR":
                raise ReviewError("NOT_A_REPOSITORY", "Open the root of a local Git repository to review changes.") from exc
            raise
        if Path(discovered).resolve() != self.root:
            raise ReviewError("SELECT_REPOSITORY_ROOT", "Open the repository root as the workspace.")
        self.workspace_id = fingerprint(str(self.root))

    def git(self, *args: str, limit: int = 4 * 1024 * 1024,
            allow_exit_one: bool = False) -> bytes:
        self.check_cancel()
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update({"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1",
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_LITERAL_PATHSPECS": "1", "LC_ALL": "C"})
        command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                   "-c", f"core.hooksPath={os.devnull}", "-c", "core.pager=cat", *args]
        try:
            with tempfile.TemporaryFile() as output:
                result = subprocess.run(command, cwd=self.root, env=env, stdout=output,
                                        stderr=subprocess.PIPE, timeout=15, check=False)
                self.check_cancel()
                if result.returncode == 1 and allow_exit_one:
                    return b""
                if result.returncode:
                    raise ReviewError("GIT_ERROR", "Git could not read this repository. Check its state and permissions.")
                if output.tell() > limit:
                    raise ReviewError("LIMIT_EXCEEDED", "Git output exceeds the configured review limit.")
                output.seek(0)
                return output.read(limit + 1)
        except FileNotFoundError as exc:
            raise ReviewError("GIT_UNAVAILABLE", "Install Git and make it available on PATH.") from exc
        except subprocess.TimeoutExpired as exc:
            raise ReviewError("GIT_TIMEOUT", "Git did not respond within 15 seconds.") from exc

    def inspect(self) -> dict:
        branch = self.git("symbolic-ref", "--quiet", "--short", "HEAD", allow_exit_one=True).decode().strip()
        branch = branch or "Detached HEAD"
        return {"workspace_id": self.workspace_id, "name": self.root.name,
                "branch": branch, "root": str(self.root)}

    def head(self) -> str | None:
        value = self.git("rev-parse", "--verify", "--quiet", "HEAD", allow_exit_one=True)
        return value.decode().strip() or None

    def safe_path(self, relative: str) -> Path:
        path = PurePosixPath(relative)
        if not relative or path.is_absolute() or any(p in {"..", ".git"} for p in path.parts) or "\0" in relative:
            raise ReviewError("INVALID_PATH", "The path is outside the selected workspace.")
        current = self.root
        for part in path.parts:
            current /= part
            if current.is_symlink():
                raise ReviewError("UNSAFE_PATH", "Symbolic links are excluded from review.")
        if not current.resolve().is_relative_to(self.root):
            raise ReviewError("INVALID_PATH", "The path is outside the selected workspace.")
        return current

    def excluded(self, relative: str) -> bool:
        return any(fnmatch.fnmatch(relative, pattern) or
                   any(fnmatch.fnmatch(part, pattern) for part in PurePosixPath(relative).parts)
                   for pattern in self.exclusions)

    def _entries(self, scope: str, paths: list[str]) -> list[tuple]:
        if scope == "untracked":
            available = set(self.git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0"))
            for path in paths:
                self.safe_path(path)
                if os.fsencode(path) not in available:
                    raise ReviewError("INVALID_SELECTION", "Select an untracked, non-ignored file.")
            return [("?", p, None, "000000", "100644", "0", "0") for p in paths]
        args = ["diff", "--raw", "-z", "--no-abbrev", "--find-renames", "--no-ext-diff", "--no-textconv"]
        if scope == "staged":
            args.append("--cached")
        fields = self.git(*args, "--").split(b"\0")
        entries = []
        cursor = 0
        while cursor < len(fields) and fields[cursor]:
            header = fields[cursor].decode("ascii").split()
            old_mode, new_mode, old_oid, new_oid, status = header
            path = os.fsdecode(fields[cursor + 1])
            cursor += 2
            old_path = None
            if status[0] in "RC":
                old_path, path = path, os.fsdecode(fields[cursor])
                cursor += 1
            entries.append((status[0], path, old_path, old_mode[1:], new_mode, old_oid, new_oid))
        return entries

    def _blob(self, oid: str) -> bytes:
        if not oid.strip("0"):
            return b""
        size = int(self.git("cat-file", "-s", oid))
        if size > self.limits.max_file_bytes:
            raise ReviewError("FILE_TOO_LARGE", f"File exceeds {self.limits.max_file_bytes // 1024} KiB.")
        return self.git("cat-file", "blob", oid, limit=self.limits.max_file_bytes)

    def untracked(self) -> list[str]:
        paths = self.git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
        return [os.fsdecode(p) for p in paths if p and not self.excluded(os.fsdecode(p))][:1000]

    def collect(self, scope: str, paths: list[str] | None = None) -> Snapshot:
        if scope not in {"staged", "unstaged", "untracked"}:
            raise ReviewError("INVALID_PARAMS", "Scope must be staged, unstaged, or untracked.")
        paths = paths or []
        if scope == "untracked" and not paths:
            raise ReviewError("INVALID_SELECTION", "Explicitly select an untracked file to review.")
        entries = self._entries(scope, paths)
        if len(entries) > 1000:
            raise ReviewError("LIMIT_EXCEEDED", "More than 1,000 changed files; narrow the repository changes.")
        changes, limitations = [], []
        used, count = 0, 0
        for status, path, old_path, old_mode, new_mode, old_oid, new_oid in entries:
            self.check_cancel()
            change = Change(path, status, old_path)
            changes.append(change)
            try:
                disk_path = self.safe_path(path)
                if old_path:
                    self.safe_path(old_path)
                if self.excluded(path) or (old_path and self.excluded(old_path)):
                    change.skip_reason = "Excluded by privacy or generated-file rules."
                elif not path.endswith(".py"):
                    change.skip_reason = "Only Python source files are supported."
                elif status == "U":
                    change.skip_reason = "Resolve merge conflicts before review."
                elif any(mode not in {"000000", "100644", "100755"} for mode in (old_mode, new_mode)):
                    change.skip_reason = "Symlinks and submodules are unsupported."
                elif count >= self.limits.max_files:
                    change.skip_reason = f"Review is limited to {self.limits.max_files} Python files."
                if change.skip_reason:
                    change.target_hash = fingerprint((scope, path, status, old_oid, new_oid, change.skip_reason))
                    continue
                before = self._blob(old_oid)
                if scope == "staged":
                    after = self._blob(new_oid)
                elif status == "D":
                    after = b""
                else:
                    with disk_path.open("rb") as stream:
                        after = stream.read(self.limits.max_file_bytes + 1)
                if len(after) > self.limits.max_file_bytes:
                    raise ReviewError("FILE_TOO_LARGE", f"File exceeds {self.limits.max_file_bytes // 1024} KiB.")
                change.target_hash = fingerprint((scope, path, old_path, status, before.hex(), after.hex()))
                if b"\0" in before + after:
                    change.skip_reason = "Binary content is unsupported."
                    continue
                if used + len(before) + len(after) > self.limits.max_context_bytes:
                    change.skip_reason = f"Total source context exceeds {self.limits.max_context_bytes // 1024} KiB."
                    continue
                change.before, change.after = before.decode("utf-8"), after.decode("utf-8")
                used += len(before) + len(after)
                count += 1
                old_lines, new_lines = change.before.splitlines(), change.after.splitlines()
                matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
                for tag, i, j, k, m in matcher.get_opcodes():
                    if tag != "equal":
                        change.removed_lines.extend(range(i + 1, j + 1))
                        change.added_lines.extend(range(k + 1, m + 1))
                        change.hunks.append({"old_start": i + 1, "old_count": j - i,
                                             "new_start": k + 1, "new_count": m - k})
                change.diff = "\n".join(difflib.unified_diff(old_lines, new_lines,
                    fromfile=old_path or path, tofile=path, lineterm=""))
            except (ReviewError, OSError, UnicodeError) as exc:
                change.before = change.after = change.diff = ""
                change.skip_reason = exc.message if isinstance(exc, ReviewError) else "File is unavailable or is not UTF-8 text."
                change.target_hash = fingerprint((scope, path, old_oid, new_oid, change.skip_reason))
        if self._entries(scope, paths) != entries:
            raise ReviewError("SNAPSHOT_CHANGED", "Repository changed while collecting context. Refresh and retry.")
        base = self.head()
        if any(c.skip_reason for c in changes):
            limitations.append("Some changes were skipped; inspect their reasons in the Changes view.")
        snapshot_hash = fingerprint((scope, base, [(c.path, c.target_hash) for c in changes]))
        return Snapshot(scope, base, changes, snapshot_hash, limitations)
