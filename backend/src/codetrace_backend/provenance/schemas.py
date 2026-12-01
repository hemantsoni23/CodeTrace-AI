from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from ..schemas import ScopeSelection, SnapshotHash


class LineRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: int = Field(ge=1, le=1000000, strict=True)
    end: int = Field(ge=1, le=1000000, strict=True)

    @model_validator(mode="after")
    def ordered(self):
        if self.end < self.start:
            raise ValueError("Range end must follow start")
        return self


PathName = Annotated[str, StringConstraints(min_length=1, max_length=4096)]
Identity = Annotated[
    str, StringConstraints(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f\x7f]+$")
]


class PathTarget(BaseModel):
    path: PathName

    @field_validator("path")
    @classmethod
    def relative_path(cls, value):
        from pathlib import PurePosixPath

        path = PurePosixPath(value)
        if (
            not value.endswith(".py")
            or value.startswith("/")
            or "\0" in value
            or any(p in {"..", ".git"} for p in path.parts)
            or str(path) != value
        ):
            raise ValueError("Use a canonical relative Python path")
        value.encode("utf-8")
        return value


class LabelCreate(ScopeSelection, PathTarget):
    repository_id: UUID
    snapshot_hash: SnapshotHash
    label: Literal["user_labelled_human", "user_labelled_ai"]
    range: LineRange | None = None


class SourceLabel(LabelCreate):
    id: UUID
    content_hash: SnapshotHash
    created_at: AwareDatetime
    source: Literal["user_action"] = "user_action"


class LabelPage(BaseModel):
    repository_id: UUID
    items: list[SourceLabel]
    total: int
    limit: int
    offset: int


class LabelDeletion(BaseModel):
    id: UUID
    deleted: Literal[True] = True


class RecordedEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relative_path: PathName
    event_id: UUID
    workspace_id: UUID
    adapter: Identity
    adapter_version: Identity
    observed_at: AwareDatetime
    event_kind: Literal["insert", "delete", "replace", "rename"]
    agent_name: Identity | None = None
    model_name: Identity | None = None
    session_id_hash: SnapshotHash | None = None
    before_hash: SnapshotHash | None = None
    after_hash: SnapshotHash | None = None
    range_old: LineRange | None = None
    range_new: LineRange | None = None

    @field_validator("relative_path")
    @classmethod
    def event_path(cls, value):
        return PathTarget.relative_path(value)


class ProvenanceEvidence(BaseModel):
    event: RecordedEvent
    origin: Literal["fixture", "adapter"]
    scope: Literal["staged", "unstaged", "untracked"]
    snapshot_hash: SnapshotHash
    mapping_status: Literal["exact_file", "exact_hunk", "unmapped", "ambiguous"]
    notes: list[str]


class ProvenanceRange(LineRange):
    source_attribution: Literal["unknown", "user_labelled_human", "user_labelled_ai"] = "unknown"
    status: Literal["unknown", "user_labelled", "conflicting"] = "unknown"
    label_ids: list[UUID]


class ProvenanceFile(BaseModel):
    path: str
    content_hash: str | None
    source_attribution: Literal["unknown", "user_labelled_human", "user_labelled_ai"] = "unknown"
    status: Literal["unknown", "user_labelled", "partial", "conflicting", "mixed_labels"] = (
        "unknown"
    )
    labelable: bool
    ranges: list[ProvenanceRange]
    labels: list[SourceLabel]
    events: list[ProvenanceEvidence]
    limitations: list[str]


class ProvenanceReport(BaseModel):
    repository_id: UUID
    scope: Literal["staged", "unstaged", "untracked"]
    paths: list[str]
    snapshot_hash: SnapshotHash
    captured_at: AwareDatetime
    freshness: Literal["matched_at_capture"] = "matched_at_capture"
    adapter_state: Literal["unavailable"] = "unavailable"
    files: list[ProvenanceFile]
    limitations: list[str]
