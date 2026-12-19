from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError

from ..errors import ServiceError
from ..jobs_store import TERMINAL
from ..storage import now
from .schemas import (
    Count,
    DatasetSummary,
    Digest,
    EvaluationCreate,
    EvaluationEnvironment,
    EvaluationJob,
    EvaluationMetrics,
    Model,
    Rate,
)

StructuralMetric = Literal[
    "completed_cases",
    "failed_cases",
    "cancelled_cases",
    "not_run_cases",
    "findings",
    "skipped_files",
    "no_checks_cases",
    "location_validity",
    "completion_rate",
    "failure_rate",
    "mean_duration_ms",
    "p95_duration_ms",
    "duration_ms",
]
QualityMetric = Literal[
    "true_positives",
    "false_positives",
    "false_negatives",
    "precision",
    "recall",
    "false_positives_per_clean_change",
]
STRUCTURAL_METRICS = list(StructuralMetric.__args__)
QUALITY_METRICS = list(QualityMetric.__args__)


class ComparisonQuality(Model):
    basis: Literal["deterministic_proxy", "human_judgment"]
    policy: Literal["exact_rule_anchor_v1", "human_issue_assignment_v1"]
    available: bool
    pending_cases: Count
    uncertain_findings: Count
    true_positives: Count | None
    false_positives: Count | None
    false_negatives: Count | None
    precision: Rate | None
    recall: Rate | None
    false_positives_per_clean_change: float | None = Field(ge=0)


class ComparedEvaluation(Model):
    id: UUID
    status: Literal["completed", "failed", "cancelled"]
    report_status: Literal["completed", "completed_with_errors", "cancelled", "timed_out"]
    dataset_sha256: Digest
    options: EvaluationCreate
    backend_version: str
    matching_policy: str
    created_at: AwareDatetime
    started_at: AwareDatetime | None
    finished_at: AwareDatetime | None
    error_code: str | None
    error_message: str | None
    environment: EvaluationEnvironment
    metrics: EvaluationMetrics
    duration_ms: float = Field(ge=0)
    quality: ComparisonQuality


class MetricDelta(Model):
    name: StructuralMetric | QualityMetric
    baseline: float | None
    candidate: float | None
    delta: float | None


class ComparedCaseResult(Model):
    status: Literal["completed", "failed", "cancelled", "not_run"]
    error_code: str | None
    checks_run: Count
    findings: Count
    skipped_files: Count
    duration_ms: float = Field(ge=0)
    snapshot_hash: Digest | None
    model: str | None
    model_digest: str | None
    runtime_version: str | None
    requested_context: str | None
    effective_context: str | None
    context_bytes: Count | None
    related_files: Count | None
    judgment_revision: Count | None
    true_positives: Count | None
    false_positives: Count | None
    false_negatives: Count | None


class ComparedCase(Model):
    id: str
    title: str
    split: Literal["development", "held_out"]
    label: Literal["issue", "clean", "ambiguous"]
    known_issues: Count
    snapshot_hash: Digest | None
    baseline: ComparedCaseResult
    candidate: ComparedCaseResult
    changed_fields: list[str]


class EvaluationComparison(Model):
    format_version: Literal[1] = 1
    comparison_policy: Literal["same_cases_and_scoring_v1"] = "same_cases_and_scoring_v1"
    computed_at: AwareDatetime
    dataset: DatasetSummary
    selected_cases: int = Field(ge=1, le=100)
    known_issues: Count
    clean_cases: Count
    ambiguous_cases: Count
    baseline: ComparedEvaluation
    candidate: ComparedEvaluation
    quality_comparable: bool
    quality_blockers: list[str]
    configuration_differences: list[str]
    environment_differences: list[str]
    structural_deltas: list[MetricDelta]
    quality_deltas: list[MetricDelta]
    cases: list[ComparedCase] = Field(min_length=1, max_length=100)
    warnings: list[str]


def quality(job):
    report = job["result"]
    model = job["options"]["provider"] == "local_model"
    judged = job["judgment_summary"] if model else None
    available = bool(judged and judged["complete"]) if model else job["status"] == "completed"
    source = judged if model else report["metrics"]
    return dict(
        basis="human_judgment" if model else "deterministic_proxy",
        policy="human_issue_assignment_v1" if model else report["matching_policy"],
        available=available,
        pending_cases=judged["pending_cases"] if judged else 0,
        uncertain_findings=judged["uncertain_findings"] if judged else 0,
        **{key: source[key] if available else None for key in QUALITY_METRICS},
    )


def compared_run(job):
    report = job["result"]
    return dict(
        **{
            key: job[key]
            for key in (
                "id",
                "status",
                "dataset_sha256",
                "options",
                "backend_version",
                "matching_policy",
                "created_at",
                "started_at",
                "finished_at",
                "error_code",
                "error_message",
            )
        },
        report_status=report["status"],
        environment=report["environment"],
        metrics=report["metrics"],
        duration_ms=report["duration_ms"],
        quality=quality(job),
    )


def case_result(job, outcome, label, run_quality):
    reviewer = outcome["reviewer"] or {}
    context = reviewer.get("context_selection") or {}
    judgment = next((item for item in job["judgments"] if item["case_id"] == outcome["id"]), None)
    counts = dict.fromkeys(("true_positives", "false_positives", "false_negatives"))
    if run_quality["available"] and label["label"] != "ambiguous":
        if run_quality["basis"] == "deterministic_proxy":
            counts = {key: outcome["score"][key] for key in counts}
        else:
            decisions = judgment["decisions"]
            tp = sum(item["verdict"] == "match" for item in decisions)
            counts = dict(
                true_positives=tp,
                false_positives=sum(item["verdict"] == "false_positive" for item in decisions),
                false_negatives=len(label["issues"]) - tp,
            )
    return dict(
        **{
            key: outcome[key]
            for key in ("status", "error_code", "checks_run", "duration_ms", "snapshot_hash")
        },
        findings=len(outcome["findings"]),
        skipped_files=len(outcome["skipped"]),
        **{key: reviewer.get(key) for key in ("model", "model_digest", "runtime_version")},
        requested_context=context.get("requested"),
        effective_context=context.get("effective"),
        context_bytes=context.get("input_bytes"),
        related_files=context.get("related_files"),
        judgment_revision=judgment["revision"] if judgment else None,
        **counts,
    )


def deltas(left, right, names, enabled=True):
    return [
        dict(
            name=key,
            baseline=left[key],
            candidate=right[key],
            delta=right[key] - left[key]
            if enabled and left[key] is not None and right[key] is not None
            else None,
        )
        for key in names
    ]


def compare(baseline, candidate):
    left, right = compared_run(baseline), compared_run(candidate)
    blockers = []
    if not left["quality"]["available"]:
        blockers.append("baseline_quality_incomplete")
    if not right["quality"]["available"]:
        blockers.append("candidate_quality_incomplete")
    if left["quality"]["policy"] != right["quality"]["policy"]:
        blockers.append("different_scoring_methods")
    configuration = [
        "request." + key
        for key in ("split", "case_ids", "provider", "local_model", "context", "timeout_seconds")
        if baseline["options"][key] != candidate["options"][key]
    ]
    configuration += [
        key for key in ("backend_version", "matching_policy") if baseline[key] != candidate[key]
    ]
    environments = [
        key for key in left["environment"] if left["environment"][key] != right["environment"][key]
    ]
    cases = []
    labels = {case["id"]: case for case in baseline["dataset"]["cases"]}
    for old, new in zip(baseline["result"]["cases"], candidate["result"]["cases"], strict=True):
        label = labels[old["id"]]
        a, b = (
            case_result(baseline, old, label, left["quality"]),
            case_result(candidate, new, label, right["quality"]),
        )
        fields = [
            key
            for key in (
                "status",
                "error_code",
                "snapshot_hash",
                "checks_run",
                "findings",
                "skipped_files",
                "model",
                "model_digest",
                "runtime_version",
                "effective_context",
                "context_bytes",
                "related_files",
            )
            if a[key] != b[key]
        ]
        if not blockers:
            fields += [
                key
                for key in ("true_positives", "false_positives", "false_negatives")
                if a[key] != b[key]
            ]
        cases.append(
            dict(
                id=old["id"],
                title=label["title"],
                split=label["split"],
                label=label["label"],
                known_issues=len(label["issues"]),
                snapshot_hash=old["snapshot_hash"]
                if old["snapshot_hash"] == new["snapshot_hash"]
                else None,
                baseline=a,
                candidate=b,
                changed_fields=fields,
            )
        )
    warnings = [
        "Draft synthetic labels and local human decisions are not independently reviewed ground truth; the public held-out split is not a blind benchmark. Subset results describe only selected cases.",
        "Delta means candidate minus baseline. Counts and valid locations do not establish finding usefulness. No finding prose, location or UUID is used to infer semantic matches or fixes.",
        "Quality deltas require completed results and the same scoring method. Deterministic exact-rule proxies and human issue assignments are distinct methods. Pending or uncertain judgments remain unscored.",
        "Single-run durations include fixture preparation, context collection, analysis and cleanup. Hardware metadata is limited to recorded OS/architecture; timing differences do not establish statistical significance or isolate a model/context effect.",
        "This is one coherent read of retained results and current judgment revisions. Later edits/deletion require another comparison. No source, Git, installed dataset, runtime or model is read; comparisons are not persisted.",
        "Provenance remains unevaluated. Original finding text and synthetic source are available separately by opening a retained run and explicitly inspecting its evidence.",
    ]
    if configuration or environments:
        warnings.append(
            "Configuration/environment differences are disclosed; this is an observational comparison, not a controlled causal experiment."
        )
    if any(job["status"] != "completed" for job in (baseline, candidate)):
        warnings.append(
            "At least one evaluation is incomplete. Structural metrics retain all selected cases; quality deltas are unavailable."
        )
    return dict(
        computed_at=now(),
        dataset={key: value for key, value in baseline["dataset"].items() if key != "cases"},
        selected_cases=len(cases),
        known_issues=sum(case["known_issues"] for case in cases),
        clean_cases=sum(case["label"] == "clean" for case in cases),
        ambiguous_cases=sum(case["label"] == "ambiguous" for case in cases),
        baseline=left,
        candidate=right,
        quality_comparable=not blockers,
        quality_blockers=blockers,
        configuration_differences=configuration,
        environment_differences=environments,
        structural_deltas=deltas(
            dict(left["metrics"], duration_ms=left["duration_ms"]),
            dict(right["metrics"], duration_ms=right["duration_ms"]),
            STRUCTURAL_METRICS,
        ),
        quality_deltas=deltas(left["quality"], right["quality"], QUALITY_METRICS, not blockers),
        cases=cases,
        warnings=warnings,
    )


class EvaluationComparisonService:
    def __init__(self, store):
        self.store = store

    def compare(self, baseline_id, candidate_id):
        if baseline_id == candidate_id:
            raise ServiceError(
                "EVALUATION_COMPARISON_SAME_RUN", "Choose two distinct retained evaluations.", 409
            )
        jobs = []
        with self.store.database.connection() as connection:
            connection.execute("BEGIN")
            for identifier in (baseline_id, candidate_id):
                value = self.store.read(connection, identifier)
                if value["status"] not in TERMINAL or value["result"] is None:
                    raise ServiceError(
                        "EVALUATION_COMPARISON_NO_REPORT",
                        "Both evaluations need retained terminal reports; queued/running work and jobs without reports cannot be compared.",
                        409,
                    )
                try:
                    job = EvaluationJob.model_validate(value).model_dump(mode="json")
                    validate_run(job)
                    jobs.append(job)
                except (ValidationError, ValueError, TypeError, KeyError, RecursionError) as error:
                    raise ServiceError(
                        "EVALUATION_COMPARISON_UNAVAILABLE",
                        "A retained evaluation cannot be compared with the current contract.",
                        409,
                    ) from error
        left, right = jobs
        if left["dataset"] != right["dataset"]:
            raise ServiceError(
                "EVALUATION_COMPARISON_INPUT_MISMATCH",
                "Choose the same pinned dataset version, hash and labels.",
                409,
            )
        a, b = left["result"]["cases"], right["result"]["cases"]
        if [case["id"] for case in a] != [case["id"] for case in b]:
            raise ServiceError(
                "EVALUATION_COMPARISON_INPUT_MISMATCH",
                "Choose evaluations with the same selected case IDs; subsets are not silently intersected.",
                409,
            )
        if any(
            old["limits"] != new["limits"]
            or (
                old["snapshot_hash"]
                and new["snapshot_hash"]
                and old["snapshot_hash"] != new["snapshot_hash"]
            )
            for old, new in zip(a, b, strict=True)
        ):
            raise ServiceError(
                "EVALUATION_COMPARISON_INPUT_MISMATCH",
                "Saved case snapshots or reader limits differ.",
                409,
            )
        return compare(left, right)


def validate_run(job):
    cases = job["result"]["cases"]
    labels = job["dataset"]["cases"]
    by_id = {case["id"]: case for case in labels}
    if (
        len({case["id"] for case in labels}) != len(labels)
        or len(labels) != job["dataset"]["case_count"]
    ):
        raise ValueError("Duplicate or missing dataset cases")
    if job["status"] == "interrupted" or (
        job["status"] == "completed"
        and (
            job["result"]["status"] != "completed"
            or any(case["status"] != "completed" or not case["snapshot_hash"] for case in cases)
        )
    ):
        raise ValueError("Inconsistent execution status")
    identifiers = set()
    for case in cases:
        files = {file["path"]: file for file in case["files"]}
        if len(files) != len(case["files"]) or (case["status"] != "completed" and case["findings"]):
            raise ValueError("Inconsistent case evidence")
        for finding in case["findings"]:
            file = files.get(finding["path"])
            if (
                finding["id"] in identifiers
                or finding["snapshot_hash"] != case["snapshot_hash"]
                or not file
                or finding["side"] != "after"
                or not any(
                    finding["line_start"] <= line <= finding["line_end"]
                    for line in file["added_lines"]
                )
            ):
                raise ValueError("Inconsistent finding identity or evidence")
            identifiers.add(finding["id"])
        if job["options"]["provider"] == "deterministic" and case["label"] != "ambiguous":
            score = case["score"]
            matches = score["matched"]
            matched_findings = [item["finding_id"] for item in matches]
            matched_issues = [item["issue_id"] for item in matches]
            unmatched, missed = score["unmatched_finding_ids"], score["missed_issue_ids"]
            issues = {issue["id"]: issue for issue in by_id[case["id"]]["issues"]}
            findings = {finding["id"]: finding for finding in case["findings"]}
            if (
                len(matches) != score["true_positives"]
                or len(unmatched) != score["false_positives"]
                or len(missed) != score["false_negatives"]
                or len(set(matched_findings + unmatched)) != len(matched_findings + unmatched)
                or set(matched_findings + unmatched) != set(findings)
                or len(set(matched_issues + missed)) != len(matched_issues + missed)
                or set(matched_issues + missed) != set(issues)
            ):
                raise ValueError("Inconsistent exact-score assignments")
            for match in matches:
                issue, finding = issues[match["issue_id"]], findings[match["finding_id"]]
                if issue["rule_id"] is None or any(
                    issue[key] != finding[key]
                    for key in ("rule_id", "rule_version", "path", "line_start", "line_end")
                ):
                    raise ValueError("Inconsistent exact-score anchor")
