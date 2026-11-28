import json
import os
import re
import secrets
import stat
from pathlib import Path

from .errors import ServiceError

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


def ensure_private_directory(path: Path) -> None:
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    info = path.stat()
    if not path.is_dir() or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ServiceError(
            "UNSAFE_DATA_DIRECTORY", "Use a user-owned data directory with permissions 0700."
        )


def open_private(path: Path, flags: int) -> int:
    try:
        descriptor = os.open(path, flags | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise ServiceError(
            "PRIVATE_FILE_ERROR", "Could not open a private service file safely."
        ) from exc
    info = os.fstat(descriptor)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o077
    ):
        os.close(descriptor)
        raise ServiceError(
            "UNSAFE_PRIVATE_FILE",
            "Service files must be user-owned regular files with permissions 0600.",
        )
    return descriptor


def read_private(path: Path, maximum: int = 4096) -> str:
    descriptor = open_private(path, os.O_RDONLY)
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        content = stream.read(maximum + 1)
    if len(content) > maximum:
        raise ServiceError("INVALID_PRIVATE_FILE", "A service file exceeds its size limit.")
    return content


def read_token(path: Path) -> str:
    value = read_private(path).strip()
    if not TOKEN_PATTERN.fullmatch(value):
        raise ServiceError(
            "INVALID_TOKEN_FILE",
            "The local token file is invalid. Stop the service before replacing it.",
        )
    return value


def load_or_create_token(path: Path) -> str:
    try:
        descriptor = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except ServiceError:
        if path.exists() or path.is_symlink():
            return read_token(path)
        raise
    value = secrets.token_urlsafe(32)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(value + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return value


def write_runtime(path: Path, payload: dict) -> None:
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    try:
        descriptor = open_private(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
