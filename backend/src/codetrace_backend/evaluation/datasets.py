import hashlib
from importlib.resources import files
from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from ..errors import ServiceError
from ..schemas import RepositoryLimits

MAX_DATASET_BYTES = 1024 * 1024
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Text = Annotated[str, Field(min_length=1, max_length=2000)]


def relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or len(value) > 256
        or path.is_absolute()
        or str(path) != value
        or any(part.startswith(".") for part in path.parts)
        or any(ord(char) < 32 or char in "\\:" for char in value)
        or not value.endswith(".py")
    ):
        raise ValueError("Expected a portable relative Python path without hidden components")
    return value


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FixtureFile(StrictModel):
    path: str
    before: str | None
    after: str | None

    _path = field_validator("path")(relative_path)

    @model_validator(mode="after")
    def content(self):
        if self.before is None and self.after is None:
            raise ValueError("A file must exist on at least one side")
        if any(len(text.encode("utf-8")) > 65536 for text in (self.before, self.after) if text):
            raise ValueError("Fixture file exceeds 64 KiB")
        return self


class ExpectedIssue(StrictModel):
    id: Identifier
    kind: Identifier
    path: str
    line_start: Annotated[int, Field(ge=1, le=10000)]
    line_end: Annotated[int, Field(ge=1, le=10000)]
    rule_id: Literal["PY001"] | None
    rule_version: Literal[1] | None
    explanation: Text

    _path = field_validator("path")(relative_path)

    @model_validator(mode="after")
    def target(self):
        if self.line_start > self.line_end or (self.rule_id is None) != (self.rule_version is None):
            raise ValueError("Issue range or rule identity is inconsistent")
        return self


class EvaluationCase(StrictModel):
    id: Identifier
    split: Literal["development", "held_out"]
    title: Annotated[str, Field(min_length=1, max_length=160)]
    label: Literal["issue", "clean", "ambiguous"]
    rationale: Text
    tags: Annotated[list[Identifier], Field(min_length=1, max_length=10)]
    files: Annotated[list[FixtureFile], Field(min_length=1, max_length=5)]
    issues: Annotated[list[ExpectedIssue], Field(max_length=20)]
    limits: RepositoryLimits = Field(default_factory=RepositoryLimits)

    @model_validator(mode="after")
    def labels(self):
        if (self.label == "issue") != bool(self.issues):
            raise ValueError("Only issue-labelled cases must declare expected issues")
        paths = {file.path: file for file in self.files}
        if len(paths) != len(self.files) or len({issue.id for issue in self.issues}) != len(
            self.issues
        ):
            raise ValueError("File paths and issue IDs must be unique within a case")
        anchors = set()
        for issue in self.issues:
            file = paths.get(issue.path)
            if not file or file.after is None or issue.line_end > len(file.after.splitlines()):
                raise ValueError("Expected evidence must exist in the after snapshot")
            anchor = (issue.path, issue.line_start, issue.line_end, issue.rule_id)
            if anchor in anchors:
                raise ValueError("Expected issues must have distinct exact anchors")
            anchors.add(anchor)
        return self


class EvaluationDataset(StrictModel):
    format_version: Literal[1]
    id: Identifier
    version: Annotated[int, Field(ge=1)]
    title: Text
    license: Literal["MIT"]
    labelled_by: Text
    label_status: Literal["draft"]
    independently_reviewed: Literal[False]
    limitations: Annotated[list[Text], Field(min_length=1, max_length=20)]
    cases: Annotated[list[EvaluationCase], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def case_ids(self):
        if len({case.id for case in self.cases}) != len(self.cases):
            raise ValueError("Case IDs must be unique")
        return self


DATASETS = {"python-review-v1": "python-review-v1.json"}


def load_dataset(identifier: str) -> tuple[EvaluationDataset, str]:
    name = DATASETS.get(identifier)
    if name is None:
        raise ServiceError(
            "EVALUATION_DATASET_NOT_FOUND", "Choose a bundled evaluation dataset.", 404
        )
    try:
        resource = files(__package__).joinpath("fixtures", name)
        with resource.open("rb") as stream:
            raw = stream.read(MAX_DATASET_BYTES + 1)
        if len(raw) > MAX_DATASET_BYTES:
            raise ValueError("Dataset size limit")
        dataset = EvaluationDataset.model_validate_json(raw)
        if dataset.id != identifier:
            raise ValueError("Dataset identity mismatch")
    except (OSError, ValueError, ValidationError) as exc:
        raise ServiceError(
            "EVALUATION_DATASET_INVALID", "The bundled dataset is unavailable or invalid.", 409
        ) from exc
    return dataset, hashlib.sha256(raw).hexdigest()


def dataset_summary(dataset: EvaluationDataset, digest: str, *, include_cases=False) -> dict:
    value = dataset.model_dump(exclude={"cases"})
    value.update(
        sha256=digest,
        case_count=len(dataset.cases),
        splits={
            split: sum(case.split == split for case in dataset.cases)
            for split in ("development", "held_out")
        },
        labels={
            label: sum(case.label == label for case in dataset.cases)
            for label in ("issue", "clean", "ambiguous")
        },
        known_issues=sum(len(case.issues) for case in dataset.cases),
    )
    if include_cases:
        value["cases"] = [
            case.model_dump(exclude={"files"}) | {"paths": [file.path for file in case.files]}
            for case in dataset.cases
        ]
    return value
