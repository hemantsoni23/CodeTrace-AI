import errno
import hashlib
import os
import stat
from pathlib import PurePosixPath

from ..errors import ServiceError

MAX_MANIFEST = 10000
INDEX_EXCLUSIONS = (
    ".local-runtime",
    ".local-checkpoints",
    ".codex",
    ".agents",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".idea",
)


def manifest(repository, untracked_paths):
    entries = {}
    seen, unsupported_python = set(), set()
    for item in repository.git("ls-files", "--stage", "-z").split(b"\0"):
        if not item:
            continue
        header, raw_path = item.split(b"\t", 1)
        seen.add(raw_path)
        if len(seen) > MAX_MANIFEST:
            raise ServiceError(
                "INDEX_LIMIT",
                "More than 10,000 tracked paths exceed the bounded index manifest.",
                413,
            )
        try:
            path = raw_path.decode("utf-8")
        except UnicodeError:
            if raw_path.endswith(b".py"):
                unsupported_python.add(raw_path)
            continue
        mode, _, stage = header.decode("ascii").split()
        entries[path] = mode if stage == "0" else "unmerged"
    if untracked_paths:
        available = set(
            repository.git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
        )
        for path in untracked_paths:
            repository.safe_path(path)
            if path.encode() not in available:
                raise ServiceError(
                    "INVALID_SELECTION",
                    "Explicit index paths must remain untracked and non-ignored.",
                    409,
                )
            entries[path] = "100644"
    excluded, candidates = len(unsupported_python), []
    for path, mode in sorted(entries.items()):
        if not path.endswith(".py"):
            continue
        if repository.excluded(path) or any(
            part in INDEX_EXCLUSIONS for part in PurePosixPath(path).parts
        ):
            excluded += 1
        else:
            candidates.append((path, mode))
    return candidates, excluded


def read_file(repository, path, limit, check):
    repository.safe_path(path)
    parts = PurePosixPath(path).parts
    directory = os.open(repository.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        descriptor = os.open(
            parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            identity = (
                before.st_dev,
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            if not stat.S_ISREG(before.st_mode):
                return None, ("non_regular", *identity), 0
            if before.st_size > limit:
                return None, ("over_budget", *identity), before.st_size
            data = bytearray()
            while len(data) <= limit:
                check()
                chunk = stream.read(min(65536, limit + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(stream.fileno())
            if (
                identity
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                or len(data) > limit
            ):
                raise ServiceError(
                    "INDEX_INPUTS_CHANGED",
                    "Saved inputs changed during indexing. Retry explicitly.",
                    409,
                )
            digest = hashlib.sha256(data).hexdigest()
            return bytes(data), ("content", digest), len(data)
    finally:
        os.close(directory)


def input_file(repository, path, mode, limit, check):
    if mode not in {"100644", "100755"}:
        return None, ("unsupported_mode", mode), 0
    try:
        return read_file(repository, path, limit, check)
    except OSError as error:
        return None, ("unavailable", error.errno or errno.EIO), 0
