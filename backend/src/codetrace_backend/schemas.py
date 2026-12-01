from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

from .context_models import ContextOptions, ContextSelection
from .files import TOKEN_PATTERN


class Health(BaseModel):
    service: Literal["codetrace"] = "codetrace"
    status: Literal["ready"] = "ready"
    api_version: Literal[1] = 1


class ServiceStatus(BaseModel):
    api_version: Literal[1] = 1
    service_version: str
    instance_id: str
    uptime_seconds: int
    capabilities: list[str]
    database: Literal["ready"] = "ready"
    schema_version: int
    registered_repositories: int
    model: Literal["not_configured"] = "not_configured"
    review_worker: Literal["idle", "running", "unavailable"] = "idle"


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr

    @field_validator("token")
    @classmethod
    def validate_token(cls, value: SecretStr) -> SecretStr:
        if not TOKEN_PATTERN.fullmatch(value.get_secret_value()):
            raise ValueError("Invalid token format")
        return value


class SessionResult(BaseModel):
    authenticated: Literal[True] = True
    csrf_token: str
    expires_in: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class StopResult(BaseModel):
    status: Literal["stopping"] = "stopping"


class RepositoryLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_files: int = Field(default=20, ge=1, le=100, strict=True)
    max_file_bytes: int = Field(default=512 * 1024, ge=1024, le=2 * 1024 * 1024, strict=True)
    max_context_bytes: int = Field(default=200 * 1024, ge=1024, le=2 * 1024 * 1024, strict=True)


Pattern = Annotated[str, StringConstraints(min_length=1, max_length=200)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RepositoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root: str = Field(
        min_length=1,
        max_length=4096,
        description="Absolute local Git root; canonicalised after explicit trust.",
    )
    trusted: StrictBool = Field(
        description="Must be true to authorise this canonical repository root."
    )
    name: DisplayName | None = None
    exclusions: list[Pattern] = Field(default_factory=list, max_length=100)
    limits: RepositoryLimits = Field(default_factory=RepositoryLimits)
    make_active: StrictBool = False

    @field_validator("trusted")
    @classmethod
    def explicit_trust(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("Explicit trust is required")
        return value

    @field_validator("root")
    @classmethod
    def valid_text_path(cls, value: str) -> str:
        if "\0" in value:
            raise ValueError("Invalid path")
        value.encode("utf-8")
        return value


class RepositoryRecord(BaseModel):
    id: UUID
    root: str
    name: str
    exclusions: list[str]
    limits: RepositoryLimits
    created_at: datetime
    updated_at: datetime
    is_active: bool


class RepositoryDetail(RepositoryRecord):
    branch: str
    head: str | None


class RepositoryPage(BaseModel):
    items: list[RepositoryRecord]
    total: int
    limit: int
    offset: int


class RepositorySelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository_id: UUID | None


class ActiveRepository(BaseModel):
    repository: RepositoryRecord | None


class Hunk(BaseModel):
    old_start: int
    old_count: int
    new_start: int
    new_count: int


class ChangedFile(BaseModel):
    path: str
    old_path: str | None
    status: str
    additions: int
    deletions: int
    hunks: list[Hunk]
    skip_reason: str | None
    target_hash: str


class DiffFile(ChangedFile):
    before: str
    after: str
    diff: str
    added_lines: list[int]
    removed_lines: list[int]


class ChangesResponse(BaseModel):
    repository_id: UUID
    scope: Literal["staged", "unstaged", "untracked"]
    base_ref: str | None
    snapshot_hash: str
    captured_at: datetime
    limits: RepositoryLimits
    limitations: list[str]
    untracked: list[str]
    files: list[ChangedFile]


class DiffResponse(ChangesResponse):
    files: list[DiffFile]


JobStatus = Literal["queued", "running", "completed", "failed", "cancelled", "interrupted"]
JobStage = Literal["collecting_context", "running_checks", "waiting_for_model", "validating"]
SnapshotHash = Annotated[str, StringConstraints(pattern="^[0-9a-f]{64}$")]


ModelName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/:+-]{0,127}$")]


class RuntimeProbe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    runtime_url: str = "http://127.0.0.1:11434"
    local_only: Literal[True]
    model: ModelName | None = None

    @field_validator("local_only", mode="before")
    @classmethod
    def explicit_local_only(cls, value):
        if value is not True:
            raise ValueError("Confirm the runtime's cloud features are disabled")
        return value

    @field_validator("runtime_url")
    @classmethod
    def loopback_only(cls, value: str) -> str:
        import re

        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{3,4})", value)
        if not match or not 1024 <= int(match[1]) <= 65535:
            raise ValueError("Use an exact http://127.0.0.1:PORT origin")
        return value


class LocalModelOptions(RuntimeProbe):
    model: ModelName
    timeout_seconds: int = Field(default=90, ge=5, le=120, strict=True)
    max_context_bytes: int = Field(default=8192, ge=1024, le=16384, strict=True)


class InstalledModel(BaseModel):
    name: str
    digest: str
    size_bytes: int


class ProviderReadiness(BaseModel):
    provider: Literal["deterministic", "local_model", "fixture"] = "local_model"
    state: Literal["ready", "model_not_selected", "model_missing"]
    runtime_url: str | None = None
    runtime_version: str | None = None
    selected_model: str | None = None
    models: list[InstalledModel] = Field(default_factory=list)


class ScopeSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Literal["staged", "unstaged", "untracked"] = "unstaged"
    paths: list[Annotated[str, StringConstraints(min_length=1, max_length=4096)]] = Field(
        default_factory=list, max_length=20
    )
    snapshot_hash: SnapshotHash | None = None

    @field_validator("paths")
    @classmethod
    def unique_paths(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Duplicate paths")
        return sorted(value)


class ContextPreviewCreate(ScopeSelection):
    context: ContextOptions = Field(default_factory=ContextOptions)
    max_bytes: int = Field(default=8192, ge=1024, le=16384, strict=True)


class ReviewCreate(ScopeSelection):
    repository_id: UUID
    provider: Literal["deterministic", "local_model"] = "deterministic"
    local_model: LocalModelOptions | None = None
    context: ContextOptions = Field(default_factory=ContextOptions)

    @model_validator(mode="after")
    def explicit_provider(self):
        if (self.provider == "local_model") != (self.local_model is not None):
            raise ValueError(
                "Local model mode requires explicit runtime/model/local-only confirmation"
            )
        if self.provider == "deterministic" and self.context.mode != "diff_only":
            raise ValueError(
                "Expanded review context requires local_model; offline context preview is available separately"
            )
        return self


class Finding(BaseModel):
    id: UUID
    fingerprint: SnapshotHash
    rule_id: Literal["PY001", "LLM001"] = "PY001"
    rule_version: Literal[1] = 1
    category: Literal["correctness", "security", "performance", "maintainability"] = "correctness"
    severity: Literal["warning", "info"] = "warning"
    title: str
    description: str
    path: str
    side: Literal["after"] = "after"
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    snapshot_hash: SnapshotHash
    location_status: Literal["validated"] = "validated"
    evidence: str
    suggested_action: str
    source_attribution: Literal["unknown"] = "unknown"


class ReviewSkip(BaseModel):
    path: str
    reason: str


class ReviewResult(BaseModel):
    context_selection: ContextSelection | None = None
    context_stale_at_completion: bool | None = None
    provider: Literal["deterministic", "local_model", "fixture"] = "deterministic"
    model: str | None = None
    model_digest: str | None = None
    runtime_version: str | None = None
    context_scope: Literal["deterministic_ast", "changed_lines", "diff_ast", "related"] = (
        "deterministic_ast"
    )
    context_bytes: int = 0
    attempts: int = 0
    latency_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    rule_ids: list[Literal["PY001", "LLM001"]] = Field(default_factory=lambda: ["PY001"])
    summary: str
    files_considered: int
    files_analyzed: int
    checks_run: int
    skipped: list[ReviewSkip]
    limitations: list[str]
    stale_at_completion: bool | None = None
    stale_checked_at: datetime | None = None
    findings: list[Finding] = Field(default_factory=list)


class JobSummary(BaseModel):
    context: ContextOptions = Field(default_factory=ContextOptions)
    provider: Literal["deterministic", "local_model"] = "deterministic"
    local_model: LocalModelOptions | None = None
    id: UUID
    repository_id: UUID
    kind: Literal["review"] = "review"
    status: JobStatus
    stage: JobStage | None
    scope: Literal["staged", "unstaged", "untracked"]
    paths: list[str]
    snapshot_hash: SnapshotHash
    base_ref: str | None
    limits: RepositoryLimits
    exclusions: list[str]
    retry_of: UUID | None
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_message: str | None


class ReviewJob(JobSummary):
    result: ReviewResult | None


class JobPage(BaseModel):
    items: list[JobSummary]
    total: int
    limit: int
    offset: int


FeedbackRating = Literal["useful", "not_useful", "unresolved"]


class FeedbackUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rating: FeedbackRating


class FindingFeedback(FeedbackUpdate):
    finding_id: UUID
    updated_at: datetime


class JobFeedback(BaseModel):
    job_id: UUID
    items: list[FindingFeedback]


class RetentionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_age_days: int | None = Field(ge=1, le=3650, strict=True)
    max_terminal_jobs: int | None = Field(ge=1, le=1000, strict=True)


class HistoryDeletion(BaseModel):
    deleted_jobs: int
    pending_jobs: int
