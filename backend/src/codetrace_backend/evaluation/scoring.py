from .datasets import EvaluationCase

MATCHING_POLICY = "exact_rule_anchor_v1"


def valid_location(finding: dict, snapshot: dict) -> bool:
    file = next((file for file in snapshot["files"] if file["path"] == finding.get("path")), None)
    start, end = finding.get("line_start"), finding.get("line_end")
    return bool(
        file
        and not file["skip_reason"]
        and finding.get("side") == "after"
        and type(start) is int
        and type(end) is int
        and 1 <= start <= end <= len(file["after"].splitlines())
        and set(file["added_lines"]).intersection(range(start, end + 1))
    )


def score_case(
    case: EvaluationCase, findings: list[dict], snapshot: dict, *, provider="deterministic"
) -> dict:
    remaining = {issue.id: issue for issue in case.issues}
    matches, unmatched, partial, invalid = [], [], [], []
    for finding in sorted(findings, key=lambda item: item["id"]):
        location = valid_location(finding, snapshot)
        if not location:
            invalid.append(finding["id"])
        if case.label == "ambiguous":
            continue
        issue = next(
            (
                issue
                for issue in remaining.values()
                if location
                and issue.rule_id is not None
                and (
                    issue.rule_id,
                    issue.rule_version,
                    issue.path,
                    issue.line_start,
                    issue.line_end,
                )
                == (
                    finding["rule_id"],
                    finding["rule_version"],
                    finding["path"],
                    finding["line_start"],
                    finding["line_end"],
                )
            ),
            None,
        )
        if issue:
            matches.append({"issue_id": issue.id, "finding_id": finding["id"]})
            del remaining[issue.id]
        else:
            unmatched.append(finding["id"])
            if location and any(
                issue.rule_id == finding["rule_id"]
                and issue.rule_version == finding["rule_version"]
                and issue.path == finding["path"]
                and issue.line_start <= finding["line_end"]
                and finding["line_start"] <= issue.line_end
                for issue in remaining.values()
            ):
                partial.append(finding["id"])
    score = {
        "policy": MATCHING_POLICY,
        "scored": case.label != "ambiguous",
        "true_positives": len(matches),
        "false_positives": len(unmatched),
        "false_negatives": len(remaining),
        "matched": matches,
        "unmatched_finding_ids": unmatched,
        "missed_issue_ids": sorted(remaining),
        "partial_finding_ids": partial,
        "invalid_location_ids": invalid,
        "unscored_findings": len(findings) if case.label == "ambiguous" else 0,
        "valid_locations": len(findings) - len(invalid),
        "finding_count": len(findings),
    }
    if provider == "local_model":
        score.update(
            scored=False,
            true_positives=None,
            false_positives=None,
            false_negatives=None,
            known_issues=len(case.issues),
            matched=[],
            unmatched_finding_ids=[],
            missed_issue_ids=[],
            partial_finding_ids=[],
            unscored_findings=len(findings),
        )
    return score


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def aggregate(cases: list[dict], provider="deterministic") -> dict:
    scores = [case["score"] for case in cases]
    tp, fp, fn = (
        sum(score[key] or 0 for score in scores)
        for key in ("true_positives", "false_positives", "false_negatives")
    )
    clean = [case for case in cases if case["label"] == "clean"]
    durations = sorted(case["duration_ms"] for case in cases if case["status"] != "not_run")
    findings = sum(score["finding_count"] for score in scores)
    completed = sum(case["status"] == "completed" for case in cases)
    failed = sum(case["status"] == "failed" for case in cases)
    attempted = sum(case["status"] != "not_run" for case in cases)
    metrics = {
        "cases": len(cases),
        "completed_cases": completed,
        "failed_cases": failed,
        "not_run_cases": len(cases) - attempted,
        "cancelled_cases": sum(case["status"] == "cancelled" for case in cases),
        "scored_cases": sum(score["scored"] for score in scores),
        "ambiguous_cases": sum(case["label"] == "ambiguous" for case in cases),
        "clean_cases": len(clean),
        "known_issues": sum(score.get("known_issues") or 0 for score in scores)
        if provider == "local_model"
        else tp + fn,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "false_positives_per_clean_change": ratio(
            sum(case["score"]["false_positives"] or 0 for case in clean), len(clean)
        ),
        "findings": findings,
        "unscored_findings": sum(score["unscored_findings"] for score in scores),
        "location_validity": ratio(sum(score["valid_locations"] for score in scores), findings),
        "failure_rate": ratio(failed, attempted),
        "completion_rate": ratio(completed, len(cases)),
        "skipped_files": sum(len(case["skipped"]) for case in cases),
        "no_checks_cases": sum(
            case["status"] == "completed" and case["checks_run"] == 0 for case in cases
        ),
        "mean_duration_ms": sum(durations) / len(durations) if durations else None,
        "p95_duration_ms": durations[max(0, (95 * len(durations) + 99) // 100 - 1)]
        if durations
        else None,
    }
    if provider == "local_model":
        for key in (
            "true_positives",
            "false_positives",
            "false_negatives",
            "precision",
            "recall",
            "false_positives_per_clean_change",
        ):
            metrics[key] = None
    return metrics
