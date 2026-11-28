import os
import sys
from dataclasses import dataclass
from pathlib import Path

from .errors import ServiceError


def default_data_dir() -> Path:
    if value := os.environ.get("CODETRACE_DATA_DIR"):
        return Path(value).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "CodeTrace"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "codetrace"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    port: int = 8765
    session_ttl: int = 3600
    max_sessions: int = 64
    max_body_bytes: int = 64 * 1024

    def __post_init__(self):
        if type(self.port) is not int or not 1024 <= self.port <= 65535:
            raise ServiceError("INVALID_CONFIG", "Port must be an integer between 1024 and 65535.")
        if not 60 <= self.session_ttl <= 86400 or not 1 <= self.max_sessions <= 1024:
            raise ServiceError("INVALID_CONFIG", "Invalid session lifetime or capacity.")
        if not 1024 <= self.max_body_bytes <= 1024 * 1024:
            raise ServiceError("INVALID_CONFIG", "Invalid request body limit.")
        object.__setattr__(self, "data_dir", self.data_dir.expanduser().resolve())

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def authority(self) -> str:
        return f"127.0.0.1:{self.port}"

    @property
    def token_file(self) -> Path:
        return self.data_dir / "access.token"

    @property
    def runtime_file(self) -> Path:
        return self.data_dir / "service.json"

    @property
    def lock_file(self) -> Path:
        return self.data_dir / "service.lock"

    @property
    def database_file(self) -> Path:
        return self.data_dir / "codetrace.sqlite3"
