from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ContextMode = Literal["diff_only", "diff_ast", "related"]


class ContextOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: ContextMode = "diff_only"
    max_related_files: int = Field(default=3, ge=1, le=5, strict=True)


class ContextItem(BaseModel):
    path: str
    content_hash: str
    source_scope: Literal["staged", "unstaged", "untracked", "saved_worktree"]
    role: Literal["enclosing_definition", "imports", "related_candidate"]
    line_start: int
    line_end: int
    reasons: list[str]
    truncated: bool
    generation_id: UUID | None = None


class ContextSkip(BaseModel):
    path: str
    reason: str


class ContextSelection(BaseModel):
    requested: ContextMode
    effective: ContextMode
    input_bytes: int
    related_files: int = 0
    generation_id: UUID | None = None
    items: list[ContextItem] = Field(default_factory=list)
    skipped: list[ContextSkip] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ContextPreview(BaseModel):
    repository_id: UUID
    scope: Literal["staged", "unstaged", "untracked"]
    snapshot_hash: str
    selection: ContextSelection
    model_input: dict
