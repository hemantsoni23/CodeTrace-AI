import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Literal

Scope = Literal["staged", "unstaged", "untracked"]
MAX_FILES = 20
MAX_FILE_BYTES = 512 * 1024
MAX_CONTEXT_BYTES = 200 * 1024
MAX_MESSAGE_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True)
class CollectionLimits:
    max_files: int = MAX_FILES
    max_file_bytes: int = MAX_FILE_BYTES
    max_context_bytes: int = MAX_CONTEXT_BYTES


def fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


@dataclass
class Change:
    path: str
    status: str
    old_path: str | None = None
    before: str = ""
    after: str = ""
    diff: str = ""
    added_lines: list[int] = field(default_factory=list)
    removed_lines: list[int] = field(default_factory=list)
    hunks: list[dict] = field(default_factory=list)
    skip_reason: str | None = None
    target_hash: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Snapshot:
    scope: str
    base_ref: str | None
    changes: list[Change]
    snapshot_hash: str
    limitations: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


