import hashlib
import json
import re
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..errors import ServiceError
from .schemas import Identity, PathTarget

HOOKS_GUIDE = "https://learn.chatgpt.com/docs/hooks"
APP_SERVER_GUIDE = "https://learn.chatgpt.com/docs/app-server"
MAX_EXAMPLE_BYTES = 16384
MAX_CANDIDATES = 20


class ToolCoverage(BaseModel):
    path: str
    status: Literal["documented_hooks", "not_validated", "not_observed"]
    limitation: str


class AdapterCapability(BaseModel):
    id: Literal["codex_hooks"] = "codex_hooks"
    agent_name: Literal["Codex"] = "Codex"
    state: Literal["capture_not_validated"] = "capture_not_validated"
    supported: Literal[False] = False
    enabled: Literal[False] = False
    reviewed_at: str = "2026-12-01"
    reviewed_cli_version: str = "0.171.0-alpha.13.2"
    runtime_detection: Literal["not_performed"] = "not_performed"
    sources: list[str]
    tool_paths: list[ToolCoverage]
    limitations: list[str]


class AdapterCapabilities(BaseModel):
    items: list[AdapterCapability]


def capabilities():
    return AdapterCapabilities(
        items=[
            AdapterCapability(
                sources=[HOOKS_GUIDE, APP_SERVER_GUIDE],
                tool_paths=[
                    ToolCoverage(
                        path="apply_patch",
                        status="documented_hooks",
                        limitation="Pre/post hooks are documented; matching file transitions have not been captured or validated by CodeTrace.",
                    ),
                    ToolCoverage(
                        path="Bash / exec_command",
                        status="documented_hooks",
                        limitation="A shell command can edit arbitrary files; command text is not treated as file evidence.",
                    ),
                    ToolCoverage(
                        path="MCP and other editor tools",
                        status="not_validated",
                        limitation="Tool-specific writes and result formats have not been validated.",
                    ),
                    ToolCoverage(
                        path="Paste / inline suggestions / manual edits",
                        status="not_observed",
                        limitation="No complete observation or authorship claim is available.",
                    ),
                ],
                limitations=[
                    "This is a dated capability assessment, not live runtime detection or attestation. The reviewed CLI is an alpha build; generated schema presence does not prove runtime behavior.",
                    "No real adapter is enabled or supported. Hook examples are supplied inputs, not verified captured events; attribution remains unknown.",
                    "Enabling capture requires a separately reviewed opt-in configuration and real pre/post snapshot tests. No agent configuration, hooks, transcripts or Git notes are read or changed by this API.",
                    "Agent identity and an explicitly supplied model name are independent of the model performing review. Missing model identity stays unknown.",
                ],
            )
        ]
    )


class CodexHookInput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    hook_event_name: Literal["PreToolUse", "PostToolUse"]
    session_id: Identity
    turn_id: Identity
    tool_use_id: Identity
    cwd: str = Field(min_length=1, max_length=4096)
    tool_name: Identity
    model: Identity | None = None
    tool_input: dict[str, Any] = Field(default_factory=dict)
    tool_response: Any = None

    @field_validator("session_id", "turn_id", "tool_use_id", "cwd", "tool_name", "model")
    @classmethod
    def utf8_metadata(cls, value):
        if value is not None:
            value.encode("utf-8")
        return value


class CodexHookInspectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: CodexHookInput


class HookCandidate(BaseModel):
    path: str
    operation_hint: Literal["add", "update", "delete", "move"]


class CodexHookInspection(BaseModel):
    repository_id: UUID
    adapter_id: Literal["codex_hooks"] = "codex_hooks"
    input_origin: Literal["supplied_example"] = "supplied_example"
    capture_verified: Literal[False] = False
    source_attribution: Literal["unknown"] = "unknown"
    status: Literal["recognized_format", "unsupported_tool", "no_candidate_paths", "partial"]
    hook_event_name: Literal["PreToolUse", "PostToolUse"]
    tool_name: str
    supplied_model_name: str | None
    session_id_hash: str
    invocation_id_hash: str
    candidates: list[HookCandidate]
    has_tool_response: bool
    omissions: list[str]
    limitations: list[str]


def inspect_hook(repository_id, event: CodexHookInput):
    candidates, omissions = [], []
    status = "unsupported_tool"
    if event.tool_name == "apply_patch":
        status = "no_candidate_paths"
        command = event.tool_input.get("command")
        try:
            command_size = len(command.encode()) if isinstance(command, str) else None
        except UnicodeError:
            command_size = None
        if command_size is None or command_size > MAX_EXAMPLE_BYTES:
            omissions.append("Expected an apply_patch command no larger than 16 KiB.")
        elif not command.strip().startswith("*** Begin Patch\n") or not command.strip().endswith(
            "*** End Patch"
        ):
            omissions.append(
                "Only the explicit apply_patch envelope is inspected; other command text is not parsed."
            )
        else:
            seen = set()
            for line in command.splitlines():
                match = re.fullmatch(r"\*\*\* (?:(Add|Update|Delete) File|Move to): (.+)", line)
                if not match:
                    continue
                action, path = match.groups()
                operation = action.lower() if action else "move"
                try:
                    PathTarget(path=path)
                except ValueError:
                    omissions.append("An unsupported or unsafe path hint was omitted.")
                    continue
                if (path, operation) in seen:
                    continue
                if len(candidates) == MAX_CANDIDATES:
                    omissions.append("Candidate path hints were limited to 20.")
                    break
                seen.add((path, operation))
                candidates.append(dict(path=path, operation_hint=operation))
            status = (
                "partial"
                if omissions
                else "recognized_format"
                if candidates
                else "no_candidate_paths"
            )
    else:
        omissions.append(
            "Shell commands, editor/MCP tools and other tool payloads are not parsed as file evidence."
        )
    session = hashlib.sha256(("codex-session:" + event.session_id).encode()).hexdigest()
    invocation = hashlib.sha256(
        json.dumps(
            [event.session_id, event.turn_id, event.tool_use_id], separators=(",", ":")
        ).encode()
    ).hexdigest()
    return CodexHookInspection(
        repository_id=repository_id,
        status=status,
        hook_event_name=event.hook_event_name,
        tool_name=event.tool_name,
        supplied_model_name=event.model,
        session_id_hash=session,
        invocation_id_hash=invocation,
        candidates=candidates,
        has_tool_response="tool_response" in event.model_fields_set,
        omissions=list(dict.fromkeys(omissions)),
        limitations=[
            "Supplied example only: identity, tool success and pre/post file hashes are not verified. Recognized format does not mean captured provenance or a validated edit.",
            "Path entries are unverified patch-header hints, not actual operations, allowed-file checks or source reads. Move/update hints do not establish precise changed ranges.",
            "Raw command/output, transcript paths and unhashed session/turn/tool-call identifiers are not returned or persisted. No event, label, job or capture setting is created.",
            "Model identity is supplied metadata only; it is never inferred from Codex, a tag, or the review provider. Missing model identity stays unknown.",
        ],
    )


def check_example_size(encoded):
    if len(encoded) > MAX_EXAMPLE_BYTES:
        raise ServiceError(
            "HOOK_EXAMPLE_TOO_LARGE", "Use a hook example no larger than 16 KiB.", 413
        )
