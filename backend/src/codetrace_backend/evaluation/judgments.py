import json

from pydantic import ValidationError

from ..errors import ServiceError
from ..storage import now
from .datasets import dataset_summary, load_dataset
from .schemas import CaseJudgment, JudgmentCreate
from .scoring import ratio


def case_for(job, case_id):
    outcome = next(
        (case for case in (job["result"] or {}).get("cases", []) if case["id"] == case_id), None
    )
    case = next((case for case in job["dataset"]["cases"] if case["id"] == case_id), None)
    if not case or not outcome:
        raise ServiceError(
            "EVALUATION_CASE_UNAVAILABLE",
            "This evaluation has no saved outcome for that case.",
            409,
        )
    return case, outcome


def judgeable_case(job, case_id):
    case, outcome = case_for(job, case_id)
    if (
        job["options"]["provider"] != "local_model"
        or job["status"] != "completed"
        or case["label"] == "ambiguous"
        or outcome["status"] != "completed"
    ):
        raise ServiceError(
            "EVALUATION_NOT_JUDGEABLE",
            "Judge completed, non-ambiguous model cases in a completed evaluation.",
            409,
        )
    return case, outcome


def validate_decisions(job, case_id, decisions):
    case, outcome = judgeable_case(job, case_id)
    ids = [decision["finding_id"] for decision in decisions]
    issues = [decision["issue_id"] for decision in decisions if decision["verdict"] == "match"]
    if (
        len(ids) != len(set(ids))
        or set(ids) != {finding["id"] for finding in outcome["findings"]}
        or len(issues) != len(set(issues))
        or not set(issues) <= {issue["id"] for issue in case["issues"]}
    ):
        raise ServiceError(
            "EVALUATION_JUDGMENT_INVALID",
            "Decide every original finding once; assign each expected issue at most once. Mark duplicates false positive or uncertain.",
            422,
        )


def summary(job, judgments):
    if job["options"]["provider"] != "local_model" or not job["result"]:
        return None
    cases = [case for case in job["result"]["cases"] if case["label"] != "ambiguous"]
    active = {item["case_id"]: item for item in judgments if item["decisions"] is not None}
    uncertain = sum(
        decision["verdict"] == "uncertain"
        for item in active.values()
        for decision in item["decisions"]
    )
    complete = job["status"] == "completed" and len(active) == len(cases) and not uncertain
    tp = sum(
        decision["verdict"] == "match" for item in active.values() for decision in item["decisions"]
    )
    fp = sum(
        decision["verdict"] == "false_positive"
        for item in active.values()
        for decision in item["decisions"]
    )
    known = job["result"]["metrics"]["known_issues"]
    clean = [case for case in cases if case["label"] == "clean"]
    clean_fp = sum(
        decision["verdict"] == "false_positive"
        for case in clean
        for decision in active.get(case["id"], {}).get("decisions", [])
    )
    return dict(
        policy="human_issue_assignment_v1",
        eligible_cases=len(cases),
        judged_cases=len(active),
        pending_cases=len(cases) - len(active),
        uncertain_findings=uncertain,
        complete=complete,
        known_issues=known,
        true_positives=tp if complete else None,
        false_positives=fp if complete else None,
        false_negatives=known - tp if complete else None,
        precision=ratio(tp, tp + fp) if complete else None,
        recall=ratio(tp, known) if complete else None,
        false_positives_per_clean_change=ratio(clean_fp, len(clean)) if complete else None,
    )


def attach_judgments(connection, job):
    try:
        judgments = [
            CaseJudgment(
                case_id=row["case_id"],
                revision=row["revision"],
                decisions=json.loads(row["decisions_json"]),
                updated_at=row["updated_at"],
            ).model_dump(mode="json")
            for row in connection.execute(
                "SELECT * FROM evaluation_judgments WHERE evaluation_id=? ORDER BY case_id",
                (job["id"],),
            )
        ]
        for item in judgments:
            judgeable_case(job, item["case_id"])
            if item["decisions"] is not None:
                validate_decisions(job, item["case_id"], item["decisions"])
        job["judgments"] = judgments
        job["judgment_summary"] = summary(job, judgments)
    except (ValidationError, ValueError, TypeError, KeyError, ServiceError) as error:
        raise ServiceError(
            "EVALUATION_UNAVAILABLE",
            "Saved evaluation judgments are incompatible or corrupt. Preserve the database before recovery.",
            409,
        ) from error


class EvaluationJudgments:
    def __init__(self, store):
        self.store = store

    def evidence(self, identifier, case_id):
        job = self.store.get(identifier)
        case, _ = case_for(job, case_id)
        dataset, digest = load_dataset(job["dataset"]["id"])
        if digest != job["dataset_sha256"]:
            raise ServiceError(
                "EVALUATION_DATASET_CHANGED",
                "The original bundled source is unavailable in this installation; historical results remain available.",
                409,
            )
        if dataset_summary(dataset, digest, include_cases=True) != job["dataset"]:
            raise ServiceError(
                "EVALUATION_UNAVAILABLE",
                "Saved labels do not match the pinned installed dataset.",
                409,
            )
        source = next(value for value in dataset.cases if value.id == case_id)
        return dict(
            dataset_sha256=digest,
            case=case,
            files=[value.model_dump(mode="json") for value in source.files],
        )

    def save(self, identifier, case_id, expected_revision, decisions):
        job = self.store.get(identifier)
        if decisions is not None:
            payload = JudgmentCreate(
                expected_revision=expected_revision, decisions=decisions
            ).model_dump(mode="json")
            decisions = payload["decisions"]
        if decisions is not None:
            validate_decisions(job, case_id, decisions)
        else:
            judgeable_case(job, case_id)
        from .store import MAX_REPORT_BYTES

        with self.store.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute(
                "SELECT 1 FROM evaluation_jobs WHERE id=?", (identifier,)
            ).fetchone():
                raise ServiceError("EVALUATION_NOT_FOUND", "Evaluation job not found.", 404)
            row = connection.execute(
                "SELECT revision FROM evaluation_judgments WHERE evaluation_id=? AND case_id=?",
                (identifier, case_id),
            ).fetchone()
            revision = row[0] if row else 0
            if expected_revision != revision:
                raise ServiceError(
                    "EVALUATION_JUDGMENT_CONFLICT",
                    "Another edit changed this judgment. Reload the evaluation before deciding again.",
                    409,
                )
            connection.execute(
                """INSERT INTO evaluation_judgments VALUES (?,?,?,?,?)
                ON CONFLICT(evaluation_id,case_id) DO UPDATE SET revision=excluded.revision,decisions_json=excluded.decisions_json,updated_at=excluded.updated_at""",
                (identifier, case_id, revision + 1, json.dumps(decisions), now()),
            )
            attach_judgments(connection, job)
            if len(json.dumps(job).encode()) + 1024 > MAX_REPORT_BYTES:
                raise ServiceError(
                    "EVALUATION_REPORT_TOO_LARGE", "The evaluation and judgments exceed 4 MiB.", 413
                )
            connection.commit()
        return self.store.get(identifier)
