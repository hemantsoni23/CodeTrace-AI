import asyncio
import json
from collections import defaultdict
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field, ValidationError

from .errors import ServiceError
from .jobs_store import JobStore, fingerprint
from .reviews import encoded_response
from .schemas import ReviewJob, SnapshotHash
from .storage import now

MAX_FINDINGS = 100
MATCHING_FIELDS = [
    "rule_id",
    "rule_version",
    "path",
    "side",
    "line_start",
    "line_end",
    "category",
    "severity",
    "normalized_title",
]


class ComparisonGroup(BaseModel):
    match_key: SnapshotHash
    status: Literal["added", "resolved", "persisting", "ambiguous"]
    baseline_finding_ids: list[UUID]
    candidate_finding_ids: list[UUID]


class ComparisonCounts(BaseModel):
    baseline_findings: int = Field(ge=0)
    candidate_findings: int = Field(ge=0)
    added: int = Field(ge=0)
    resolved: int = Field(ge=0)
    persisting: int = Field(ge=0)
    ambiguous: int = Field(ge=0)


class ReviewComparison(BaseModel):
    computed_at: AwareDatetime
    candidate_only: Literal[True] = True
    matching_version: Literal["exact_location_title_v1"] = "exact_location_title_v1"
    matching_fields: list[str]
    baseline: ReviewJob
    candidate: ReviewJob
    input_differences: list[str]
    configuration_differences: list[str]
    counts: ComparisonCounts
    groups: list[ComparisonGroup]
    warnings: list[str]


def match_key(finding):
    return (
        finding.rule_id,
        finding.rule_version,
        finding.path,
        finding.side,
        finding.line_start,
        finding.line_end,
        finding.category,
        finding.severity,
        " ".join(finding.title.casefold().split()),
    )


def compare(baseline: ReviewJob, candidate: ReviewJob):
    left, right = baseline.result, candidate.result
    grouped = defaultdict(lambda: [[], []])
    for side, result in enumerate((left, right)):
        for finding in result.findings:
            grouped[match_key(finding)][side].append(finding.id)
    groups, counts = [], dict.fromkeys(("added", "resolved", "persisting", "ambiguous"), 0)
    for key, (old, new) in sorted(grouped.items()):
        status = (
            "ambiguous"
            if len(old) > 1 or len(new) > 1
            else "persisting"
            if old and new
            else "resolved"
            if old
            else "added"
        )
        counts[status] += 1
        groups.append(
            dict(
                match_key=fingerprint(key),
                status=status,
                baseline_finding_ids=sorted(old),
                candidate_finding_ids=sorted(new),
            )
        )
    input_differences = [
        name
        for name in ("scope", "paths", "snapshot_hash", "base_ref", "limits", "exclusions")
        if getattr(baseline, name) != getattr(candidate, name)
    ]
    configuration_differences = [
        "request." + name
        for name in ("provider", "local_model", "context")
        if getattr(baseline, name) != getattr(candidate, name)
    ] + [
        "result." + name
        for name in (
            "provider",
            "model",
            "model_digest",
            "runtime_version",
            "rule_ids",
            "context_scope",
            "context_selection",
        )
        if getattr(left, name) != getattr(right, name)
    ]
    warnings = [
        "Candidate comparison only: added/resolved mean present only in the candidate/baseline result; persisting means an exact comparison key matches. These are not bug-introduction, fix or semantic-equivalence verdicts.",
        "Matching uses exact rule/version/path/side/line range/category/severity and casefolded whitespace-collapsed title. Snapshot fingerprints, IDs, descriptions, evidence, actions, model identity and feedback are not match keys. No moved-line, rename or fuzzy matching is attempted.",
        "Duplicate keys on either side are ambiguous groups; no arbitrary pairing or deduplication is performed. Counts describe groups plus retained finding totals, not precision, recall, quality or authorship percentages.",
        "This reads retained history only, not current source, Git, labels or models. Historical evidence and completion freshness are not checked against current files. Findings/model text may quote source; source labels remain separate.",
        "Runs may differ in coverage, skips, budgets, provider, context or model behavior. Fewer findings do not establish improvement. Deleted history is unavailable; comparisons are not persisted.",
    ]
    if input_differences:
        warnings.append(
            "Saved input/policy differences are disclosed; matching coordinates do not establish identical source."
        )
    if configuration_differences:
        warnings.append(
            "Reviewer/context configuration differs; this is not a controlled quality comparison."
        )
    if any(
        result.skipped or result.files_analyzed < result.files_considered or not result.checks_run
        for result in (left, right)
    ):
        warnings.append(
            "At least one run has skips or incomplete file coverage; absence of a finding may reflect an omitted check."
        )
    if any(
        result.stale_at_completion is not False or result.context_stale_at_completion
        for result in (left, right)
    ):
        warnings.append(
            "At least one completion has stale or unknown freshness metadata. No current freshness check is performed."
        )
    return dict(
        computed_at=now(),
        matching_fields=MATCHING_FIELDS,
        baseline=baseline,
        candidate=candidate,
        input_differences=input_differences,
        configuration_differences=configuration_differences,
        counts=dict(
            baseline_findings=len(left.findings), candidate_findings=len(right.findings), **counts
        ),
        groups=groups,
        warnings=warnings,
    )


class ComparisonService:
    def __init__(self, database):
        self.database = database

    def compare(self, baseline_id, candidate_id):
        if baseline_id == candidate_id:
            raise ServiceError("COMPARISON_SAME_RUN", "Choose two distinct saved review runs.", 409)
        jobs = []
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            for identifier in (baseline_id, candidate_id):
                row = connection.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone()
                if row is None:
                    raise ServiceError("JOB_NOT_FOUND", "Review job not found.", 404)
                if row["status"] != "completed" or row["result_json"] is None:
                    raise ServiceError(
                        "COMPARISON_NOT_COMPLETED", "Both runs must have completed results.", 409
                    )
                findings = connection.execute(
                    "SELECT payload_json FROM findings WHERE job_id=? ORDER BY rowid LIMIT ?",
                    (identifier, MAX_FINDINGS + 1),
                ).fetchall()
                if len(findings) > MAX_FINDINGS:
                    raise ServiceError(
                        "COMPARISON_LIMIT",
                        "At most 100 retained findings per run can be compared; no partial comparison was produced.",
                        409,
                    )
                try:
                    value = JobStore.record(row)
                    value["result"]["findings"] = [json.loads(item[0]) for item in findings]
                    job = ReviewJob.model_validate(value)
                    if any(f.snapshot_hash != job.snapshot_hash for f in job.result.findings):
                        raise ValueError()
                except (ValidationError, ValueError, TypeError, KeyError, RecursionError) as error:
                    raise ServiceError(
                        "COMPARISON_UNAVAILABLE",
                        "A retained result cannot be compared with the current contract.",
                        409,
                    ) from error
                jobs.append(job)
        if jobs[0].repository_id != jobs[1].repository_id:
            raise ServiceError(
                "COMPARISON_REPOSITORY_MISMATCH",
                "Choose runs from the same repository registration.",
                409,
            )
        return compare(*jobs)


def comparison_router(service, authenticate):
    router = APIRouter(prefix="/api/v1", tags=["history"])

    @router.get(
        "/reviews/compare", response_model=ReviewComparison, dependencies=[Depends(authenticate)]
    )
    async def compare_reviews(baseline_id: UUID, candidate_id: UUID):
        payload = await asyncio.to_thread(service.compare, str(baseline_id), str(candidate_id))
        return encoded_response(payload, ReviewComparison)

    return router
