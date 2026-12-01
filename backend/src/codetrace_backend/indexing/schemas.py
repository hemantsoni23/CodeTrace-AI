from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ..schemas import JobStatus, SnapshotHash

IndexPath = Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class IndexLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_files: int = Field(default=1000, ge=1, le=5000, strict=True)
    max_file_bytes: int = Field(default=524288, ge=1024, le=2097152, strict=True)
    max_total_bytes: int = Field(default=16777216, ge=1024, le=67108864, strict=True)
    timeout_seconds: int = Field(default=60, ge=5, le=120, strict=True)


class IndexCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    untracked_paths: list[IndexPath] = Field(default_factory=list, max_length=20)
    limits: IndexLimits = Field(default_factory=IndexLimits)

    @field_validator("untracked_paths")
    @classmethod
    def paths(cls, value):
        from pathlib import PurePosixPath

        for path in value:
            path.encode("utf-8")
            parts = PurePosixPath(path).parts
            if (
                not parts
                or path.startswith("/")
                or any(p in {"..", ".git"} for p in parts)
                or "\0" in path
            ):
                raise ValueError("Use relative paths without traversal or Git metadata")
            if str(PurePosixPath(path)) != path or not path.endswith(".py"):
                raise ValueError("Select canonical relative Python paths")
        if len(set(value)) != len(value):
            raise ValueError("Duplicate paths")
        return sorted(value)


class IndexedSymbol(BaseModel):
    name: str
    qualified_name: str
    parent: str | None
    kind: Literal["function", "async_function", "class"]
    line_start: int
    definition_line: int
    line_end: int


class IndexedImport(BaseModel):
    module: str
    name: str | None
    alias: str | None
    level: int
    scope: str | None
    line_start: int
    line_end: int


class CandidateReference(BaseModel):
    name: str
    scope: str | None
    line: int
    relationship: Literal["syntactic_call_candidate"] = "syntactic_call_candidate"


class IndexedTerm(BaseModel):
    term: str
    frequency: int


class IndexedFileSummary(BaseModel):
    terms_count: int = 0
    path: str
    content_hash: SnapshotHash | None
    extractor_version: str
    status: Literal["indexed", "parse_error", "skipped"]
    byte_count: int
    line_count: int
    symbols_count: int
    imports_count: int
    references_count: int
    limitations: list[str]


class IndexedFile(IndexedFileSummary):
    terms: list[IndexedTerm] = Field(default_factory=list)
    symbols: list[IndexedSymbol]
    imports: list[IndexedImport]
    references: list[CandidateReference]


class IndexedFileDetail(IndexedFile):
    repository_id: UUID
    generation_id: UUID


class IndexedFilePage(BaseModel):
    repository_id: UUID
    generation_id: UUID | None
    items: list[IndexedFileSummary]
    total: int
    limit: int
    offset: int


class IndexResult(BaseModel):
    generation_id: UUID
    snapshot_hash: SnapshotHash
    extractor_version: str
    files_considered: int
    files_stored: int
    files_parsed: int
    files_reused: int
    files_removed: int
    files_skipped: int
    parse_errors: int
    files_omitted: int
    excluded_paths: int
    bytes_read: int
    symbols: int
    imports: int
    references: int
    partial: bool
    limitations: list[str]


class IndexJob(BaseModel):
    id: UUID
    repository_id: UUID
    kind: Literal["index"] = "index"
    status: JobStatus
    stage: Literal["scanning", "parsing", "validating"] | None
    source: Literal["saved_worktree"] = "saved_worktree"
    options: IndexCreate
    exclusions: list[str]
    processed_files: int
    total_files: int
    cancel_requested: bool
    retry_of: UUID | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_message: str | None
    result: IndexResult | None


class IndexStatus(BaseModel):
    repository_id: UUID
    source: Literal["saved_worktree"] = "saved_worktree"
    freshness: Literal["not_checked"] = "not_checked"
    indexed_at: datetime | None
    result: IndexResult | None
    latest_job: IndexJob | None


class IndexDeletion(BaseModel):
    deleted_files: int
    deleted_jobs: int


class SearchHit(BaseModel):
    path: str
    content_hash: str | None
    kind: Literal["filename", "symbol", "lexical"]
    symbol: str | None
    line_start: int | None
    line_end: int | None
    score: int
    reasons: list[str]


class SearchPage(BaseModel):
    repository_id: UUID
    generation_id: UUID | None
    query: str
    kind: Literal["all", "filename", "symbol", "lexical"]
    items: list[SearchHit]
    total: int
    limit: int
    offset: int
    freshness: Literal["not_checked"] = "not_checked"
    limitations: list[str]


class SourceLine(BaseModel):
    line: int
    text: str


class IndexedSource(BaseModel):
    repository_id: UUID
    generation_id: UUID
    path: str
    content_hash: str
    source_scope: Literal["saved_worktree"] = "saved_worktree"
    freshness: Literal["matched_at_read"] = "matched_at_read"
    line_start: int
    line_end: int
    lines: list[SourceLine]
    truncated: bool
