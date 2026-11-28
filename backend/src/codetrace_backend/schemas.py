from typing import Literal

from pydantic import BaseModel, ConfigDict, SecretStr, field_validator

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
    database: Literal["not_configured"] = "not_configured"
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
