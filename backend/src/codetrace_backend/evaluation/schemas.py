from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ..context_models import ContextOptions, ContextSelection
from ..schemas import Finding, JobStatus, LocalModelOptions, RepositoryLimits, ReviewSkip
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
    provider: Literal["deterministic", "local_model"] = "deterministic"
    local_model: LocalModelOptions | None = None
    context: ContextOptions = Field(default_factory=ContextOptions)
    timeout_seconds: int = Field(default=60, ge=1, le=300, strict=True)
    expected_sha256: Digest | None = None
    case_ids: list[Identifier] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def explicit_provider(self):
        if len(self.case_ids) != len(set(self.case_ids)):
            raise ValueError("Duplicate case IDs")
        self.case_ids.sort()
        if (self.provider == "local_model") != (self.local_model is not None):
            raise ValueError("Model evaluation requires an explicit local-only runtime and model")
        if self.provider == "deterministic" and self.context != ContextOptions():
            raise ValueError("Expanded context is available only for model evaluation")
        return self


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
    true_positives: Count | None
    false_positives: Count | None
    false_negatives: Count | None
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
    true_positives: Count | None
    false_positives: Count | None
    false_negatives: Count | None
    known_issues: Count | None = None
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
    reviewer: "EvaluationReviewer | None" = None


class EvaluationReviewer(Model):
    model: str | None
    model_digest: str | None
    runtime_version: str | None
    context_selection: ContextSelection | None
    attempts: Count
    prompt_tokens: Count | None
    completion_tokens: Count | None


class EvaluationConfiguration(Model):
    provider: Literal["deterministic", "local_model"]
    rules: dict[str, int]
    context_mode: Literal["not_applicable", "diff_only", "diff_ast", "related"]
    local_model: LocalModelOptions | None = None
    context: ContextOptions = Field(default_factory=ContextOptions)
    case_ids: list[Identifier] = Field(default_factory=list, max_length=100)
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
    judgments: list["CaseJudgment"] = Field(default_factory=list)
    judgment_summary: "JudgmentSummary | None" = None


class FindingDecision(Model):
    finding_id: UUID
    verdict: Literal["match", "false_positive", "uncertain"]
    issue_id: Identifier | None = None

    @model_validator(mode="after")
    def matched_issue(self):
        if (self.verdict == "match") != (self.issue_id is not None):
            raise ValueError("Only a match must name an expected issue")
        return self


class JudgmentCreate(Model):
    expected_revision: int = Field(ge=0, strict=True)
    decisions: list[FindingDecision] = Field(max_length=100)


class CaseJudgment(Model):
    case_id: Identifier
    revision: int = Field(ge=1)
    decisions: list[FindingDecision] | None = Field(max_length=100)
    updated_at: AwareDatetime


class JudgmentSummary(Model):
    policy: Literal["human_issue_assignment_v1"] = "human_issue_assignment_v1"
    eligible_cases: Count
    judged_cases: Count
    pending_cases: Count
    uncertain_findings: Count
    complete: bool
    known_issues: Count
    true_positives: Count | None
    false_positives: Count | None
    false_negatives: Count | None
    precision: Rate | None
    recall: Rate | None
    false_positives_per_clean_change: Annotated[float, Field(ge=0)] | None


class EvaluationEvidence(Model):
    dataset_sha256: Digest
    case: DatasetCase
    files: list["EvidenceFile"] = Field(max_length=5)


class EvidenceFile(Model):
    path: str
    before: str | None
    after: str | None


class EvaluationPage(Model):
    items: list[EvaluationSummary]
    total: Count
    limit: int
    offset: Count


class EvaluationDeletion(Model):
    deleted_evaluations: Literal[1] = 1
    deleted_datasets: Literal[0, 1]
