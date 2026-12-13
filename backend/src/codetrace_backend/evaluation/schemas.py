from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..schemas import Finding, JobStatus, RepositoryLimits, ReviewSkip
from .datasets import ExpectedIssue, Identifier, Text

Split = Literal["development", "held_out", "all"]
Count = Annotated[int, Field(ge=0)]
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Rate = Annotated[float, Field(ge=0, le=1)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class DatasetCase(Model):
    id: Identifier
    split: Literal["development", "held_out"]
    title: str
    label: Literal["issue", "clean", "ambiguous"]
    rationale: Text
    tags: list[Identifier]
    issues: list[ExpectedIssue]
    limits: RepositoryLimits
    paths: list[str]


class DatasetSummary(Model):
    format_version: Literal[1]
    id: Identifier
    version: int = Field(ge=1)
    title: Text
    license: Literal["MIT"]
    labelled_by: Text
    label_status: Literal["draft"]
    independently_reviewed: Literal[False]
    limitations: list[Text]
    sha256: Digest
    case_count: int = Field(ge=1, le=100)
    splits: dict[str, Count]
    labels: dict[str, Count]
    known_issues: Count


class DatasetDetail(DatasetSummary):
    cases: list[DatasetCase] = Field(min_length=1, max_length=100)


class DatasetPage(Model):
    items: list[DatasetSummary]
    total: Count
    limit: int
    offset: Count


class EvaluationCreate(Model):
    dataset_id: Identifier
    split: Split = "development"
    provider: Literal["deterministic"] = "deterministic"
    timeout_seconds: int = Field(default=60, ge=1, le=300, strict=True)
    expected_sha256: Digest | None = None


class EvaluationMetrics(Model):
    cases: Count
    completed_cases: Count
    failed_cases: Count
    not_run_cases: Count
    cancelled_cases: Count
    scored_cases: Count
    ambiguous_cases: Count
    clean_cases: Count
    known_issues: Count
    true_positives: Count
    false_positives: Count
    false_negatives: Count
    precision: Rate | None
    recall: Rate | None
    false_positives_per_clean_change: Annotated[float, Field(ge=0)] | None
    findings: Count
    unscored_findings: Count
    location_validity: Rate | None
    failure_rate: Rate | None
    completion_rate: Rate | None
    skipped_files: Count
    no_checks_cases: Count
    mean_duration_ms: Annotated[float, Field(ge=0)] | None
    p95_duration_ms: Annotated[float, Field(ge=0)] | None


class IssueMatch(Model):
    issue_id: Identifier
    finding_id: UUID


class CaseScore(Model):
    policy: Literal["exact_rule_anchor_v1"]
    scored: bool
    true_positives: Count
    false_positives: Count
    false_negatives: Count
    matched: list[IssueMatch]
    unmatched_finding_ids: list[UUID]
    missed_issue_ids: list[Identifier]
    partial_finding_ids: list[UUID]
    invalid_location_ids: list[UUID]
    unscored_findings: Count
    valid_locations: Count
    finding_count: Count


class OutcomeFile(Model):
    path: str
    status: str
    old_path: str | None
    added_lines: list[int]
    skip_reason: str | None


class CaseOutcome(Model):
    id: Identifier
    split: Literal["development", "held_out"]
    label: Literal["issue", "clean", "ambiguous"]
    status: Literal["completed", "failed", "cancelled", "not_run"]
    error_code: str | None
    duration_ms: float = Field(ge=0)
    snapshot_hash: Digest | None
    limits: RepositoryLimits
    checks_run: Count
    skipped: list[ReviewSkip]
    limitations: list[str]
    files: list[OutcomeFile] = Field(max_length=5)
    findings: list[Finding] = Field(max_length=100)
    score: CaseScore


class EvaluationConfiguration(Model):
    provider: Literal["deterministic"]
    rules: dict[Literal["PY001"], Literal[1]]
    context_mode: Literal["not_applicable"]
    scope: Literal["unstaged"]
    timeout_seconds: int = Field(ge=1, le=300)


class EvaluationEnvironment(Model):
    backend_version: str
    engine_version: str
    python: str
    git: str
    system: str
    machine: str


class UnevaluatedProvenance(Model):
    status: Literal["not_evaluated"]
    coverage: None
    accuracy: None
    unknown_rate: None
    ambiguity_rate: None


class EvaluationReport(Model):
    format_version: Literal[1]
    id: UUID
    status: Literal["completed", "completed_with_errors", "cancelled", "timed_out"]
    started_at: AwareDatetime
    finished_at: AwareDatetime
    duration_ms: float = Field(ge=0)
    dataset: DatasetSummary
    split: Split
    configuration: EvaluationConfiguration
    environment: EvaluationEnvironment
    matching_policy: Literal["exact_rule_anchor_v1"]
    metric_basis: str
    limitations: list[str]
    metrics: EvaluationMetrics
    provenance: UnevaluatedProvenance
    cases: list[CaseOutcome] = Field(min_length=1, max_length=100)


class EvaluationSummary(Model):
    id: UUID
    kind: Literal["evaluation"] = "evaluation"
    status: JobStatus
    stage: Literal["evaluating"] | None
    dataset_sha256: Digest
    dataset: DatasetSummary
    options: EvaluationCreate
    backend_version: str
    matching_policy: Literal["exact_rule_anchor_v1"]
    processed_cases: Count
    total_cases: int = Field(ge=1, le=100)
    cancel_requested: bool
    retry_of: UUID | None
    created_at: AwareDatetime
    started_at: AwareDatetime | None
    finished_at: AwareDatetime | None
    error_code: str | None
    error_message: str | None


class EvaluationJob(EvaluationSummary):
    dataset: DatasetDetail
    result: EvaluationReport | None


class EvaluationPage(Model):
    items: list[EvaluationSummary]
    total: Count
    limit: int
    offset: Count


class EvaluationDeletion(Model):
    deleted_evaluations: Literal[1] = 1
    deleted_datasets: Literal[0, 1]
