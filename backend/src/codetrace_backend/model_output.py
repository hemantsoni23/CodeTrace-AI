import json
import threading
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .errors import ServiceError
from .jobs_store import fingerprint
from .review_rules import checkpoint
from .schemas import Finding

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ModelFinding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    category: Literal["correctness", "security", "performance", "maintainability"]
    severity: Literal["warning", "info"]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    description: Text
    suggested_action: Text


class ModelOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    findings: list[ModelFinding] = Field(max_length=20)


def validate_model_output(content: str, context: dict, cancel: threading.Event) -> list[dict]:
    try:
        if len(content.encode()) > 64 * 1024:
            raise ValueError()
        payload = json.loads(content)
        output = ModelOutput.model_validate(payload)
        files = {item["path"]: item for item in context["files"]}
        findings, seen = [], set()
        for item in output.findings:
            checkpoint(cancel)
            file = files.get(item.path)
            if (
                not file
                or item.path.startswith("/")
                or "\0" in item.path
                or any(part in {"..", ".git"} for part in item.path.replace("\\", "/").split("/"))
                or item.line_end < item.line_start
            ):
                raise ValueError()
            lines = {line["line"] for line in file["after"]}
            if item.line_end - item.line_start > len(lines) or not all(
                line in lines for line in range(item.line_start, item.line_end + 1)
            ):
                raise ValueError()
            if not any(item.line_start <= line <= item.line_end for line in file["added_lines"]):
                raise ValueError()
            for text in (item.title, item.description, item.suggested_action):
                if any(ord(char) < 32 and char not in "\n\t" for char in text):
                    raise ValueError()
            identity = fingerprint(
                [
                    "LLM001",
                    1,
                    context["snapshot_hash"],
                    item.path,
                    item.line_start,
                    item.line_end,
                    item.category,
                    item.title.casefold(),
                ]
            )
            if identity in seen:
                continue
            seen.add(identity)
            findings.append(
                Finding(
                    id=uuid4(),
                    fingerprint=identity,
                    rule_id="LLM001",
                    category=item.category,
                    severity=item.severity,
                    title=item.title,
                    description=item.description,
                    path=item.path,
                    line_start=item.line_start,
                    line_end=item.line_end,
                    snapshot_hash=context["snapshot_hash"],
                    evidence="Model-proposed location validated against supplied changed after-side context. This validates a location, not the conclusion.",
                    suggested_action=item.suggested_action,
                ).model_dump(mode="json")
            )
        return findings
    except (
        ValidationError,
        ValueError,
        TypeError,
        RecursionError,
        MemoryError,
        UnicodeError,
    ) as error:
        raise ServiceError(
            "MODEL_OUTPUT_INVALID",
            "Model output failed schema or evidence validation; no partial findings were retained.",
            502,
        ) from error
