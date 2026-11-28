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
)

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
