import json
from uuid import uuid4

from pydantic import ValidationError

from .. import __version__
from ..errors import ServiceError
from ..jobs_store import RETRYABLE, TERMINAL, check_capacity, fingerprint, next_job
from ..storage import Database, now
from .schemas import DatasetDetail, EvaluationCreate, EvaluationReport
from .scoring import MATCHING_POLICY, aggregate

MAX_DATASETS = 100
MAX_REPORT_BYTES = 4 * 1024 * 1024
SELECT = """SELECT e.*, d.manifest_json AS dataset_json
    FROM evaluation_jobs e JOIN evaluation_datasets d ON e.dataset_sha256=d.sha256"""
SUMMARY_COLUMNS = "id,dataset_sha256,status,stage,split,options_json,backend_version,matching_policy,processed_cases,total_cases,request_hash,idempotency_hash,retry_of,cancel_requested,created_at,started_at,finished_at,error_code,error_message".split(
    ","
)
SUMMARY_SELECT = SELECT.replace(
    "e.*", ",".join("e." + column for column in SUMMARY_COLUMNS) + ",NULL AS result_json"
)


def selected_cases(manifest, split, case_ids=()):
    return [
        case
        for case in manifest["cases"]
        if (split == "all" or case["split"] == split) and (not case_ids or case["id"] in case_ids)
    ]


def checked_report(value: dict, job: dict) -> dict:
    report = EvaluationReport.model_validate(value).model_dump(mode="json")
    expected = selected_cases(job["dataset"], job["options"]["split"], job["options"]["case_ids"])
    if (
        report["id"] != job["id"]
        or report["dataset"]
        != {key: value for key, value in job["dataset"].items() if key != "cases"}
        or report["split"] != job["options"]["split"]
        or report["configuration"]["timeout_seconds"] != job["options"]["timeout_seconds"]
        or report["environment"]["backend_version"] != job["backend_version"]
        or report["matching_policy"] != job["matching_policy"]
        or [case["id"] for case in report["cases"]] != [case["id"] for case in expected]
        or report["configuration"]["provider"] != job["options"]["provider"]
        or report["configuration"]["local_model"] != job["options"]["local_model"]
        or report["configuration"]["context"] != job["options"]["context"]
        or report["configuration"]["case_ids"] != job["options"]["case_ids"]
        or report["configuration"]["rules"]
        != ({"LLM001": 1} if job["options"]["provider"] == "local_model" else {"PY001": 1})
        or report["configuration"]["context_mode"]
        != (
            job["options"]["context"]["mode"]
            if job["options"]["provider"] == "local_model"
            else "not_applicable"
        )
        or aggregate(report["cases"], job["options"]["provider"]) != report["metrics"]
    ):
        raise ValueError("Report identity or aggregate mismatch")
    for outcome, case in zip(report["cases"], expected, strict=True):
        score = outcome["score"]
        if job["options"]["provider"] == "local_model" and (
            any(
                score[key] is not None
                for key in ("true_positives", "false_positives", "false_negatives")
            )
            or score["scored"]
            or score["matched"]
            or score["unmatched_finding_ids"]
            or score["missed_issue_ids"]
            or score["partial_finding_ids"]
            or score["unscored_findings"] != len(outcome["findings"])
        ):
            raise ValueError("Model quality requires separate human judgments")
        if (
            outcome["label"] != case["label"]
            or outcome["split"] != case["split"]
            or score["policy"] != job["matching_policy"]
            or (
                score["known_issues"] != len(case["issues"])
                if job["options"]["provider"] == "local_model"
                else score["true_positives"] + score["false_negatives"] != len(case["issues"])
            )
            or score["finding_count"] != len(outcome["findings"])
        ):
            raise ValueError("Report case mismatch")
    metadata = {key: value for key, value in job.items() if key != "result"}
    if (
        len(json.dumps(report).encode()) + len(json.dumps(metadata).encode()) + 1024
        > MAX_REPORT_BYTES
    ):
        raise ServiceError("EVALUATION_REPORT_TOO_LARGE", "Evaluation report exceeds 4 MiB.", 413)
    return report


class EvaluationStore:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def record(row, *, detail=True):
        value = dict(row)
        try:
            value["options"] = EvaluationCreate.model_validate_json(
                value.pop("options_json")
            ).model_dump(mode="json")
            split = value.pop("split")
            value["dataset"] = DatasetDetail.model_validate_json(
                value.pop("dataset_json")
            ).model_dump(mode="json")
            if (
                value["dataset_sha256"] != value["dataset"]["sha256"]
                or split != value["options"]["split"]
                or value["options"]["dataset_id"] != value["dataset"]["id"]
                or value["options"]["expected_sha256"] not in (None, value["dataset_sha256"])
                or value["total_cases"]
                != len(
                    selected_cases(
                        value["dataset"], value["options"]["split"], value["options"]["case_ids"]
                    )
                )
                or not 0 <= value["processed_cases"] <= value["total_cases"]
            ):
                raise ValueError("Stored evaluation identity mismatch")
            encoded = value.pop("result_json", None)
            if detail:
                if encoded and len(encoded.encode()) > MAX_REPORT_BYTES:
                    raise ValueError("Stored report exceeds the response bound")
                value["result"] = checked_report(json.loads(encoded), value) if encoded else None
            else:
                value["dataset"].pop("cases")
        except (ValidationError, ValueError, TypeError, KeyError) as error:
            raise ServiceError(
                "EVALUATION_UNAVAILABLE",
                "Stored evaluation data is incompatible or corrupt. Preserve the database before recovery.",
                409,
            ) from error
        value["cancel_requested"] = bool(value["cancel_requested"])
        value["kind"] = "evaluation"
        value.pop("request_hash")
        value.pop("idempotency_hash")
        return value

    def get(self, identifier):
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            return self.read(connection, identifier)

    def read(self, connection, identifier):
        row = connection.execute(SELECT + " WHERE e.id=?", (identifier,)).fetchone()
        if row is None:
            raise ServiceError("EVALUATION_NOT_FOUND", "Evaluation job not found.", 404)
        job = self.record(row)
        if connection.execute("PRAGMA user_version").fetchone()[0] >= 9:
            from .judgments import attach_judgments

            attach_judgments(connection, job)
        return job

    def replay(self, key, request_hash):
        if key is None:
            return None
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT id,request_hash FROM evaluation_jobs WHERE idempotency_hash=?",
                (fingerprint(key),),
            ).fetchone()
        if row is None:
            return None
        if row["request_hash"] != request_hash:
            raise ServiceError(
                "IDEMPOTENCY_CONFLICT", "This evaluation key belongs to another request.", 409
            )
        return self.get(row["id"])

    def create(self, options, manifest, key, request_hash, retry_of=None):
        manifest = DatasetDetail.model_validate(manifest).model_dump(mode="json")
        count = len(selected_cases(manifest, options["split"], options["case_ids"]))
        if not count:
            raise ServiceError("EVALUATION_SPLIT_EMPTY", "The selected dataset split has no cases.")
        identifier = str(uuid4())
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            replay = self.replay(key, request_hash)
            if replay:
                return replay
            if retry_of:
                parent = connection.execute(
                    "SELECT status,dataset_sha256 FROM evaluation_jobs WHERE id=?", (retry_of,)
                ).fetchone()
                if (
                    not parent
                    or parent["status"] not in RETRYABLE
                    or parent["dataset_sha256"] != manifest["sha256"]
                ):
                    raise ServiceError(
                        "JOB_NOT_RETRYABLE",
                        "Only unsuccessful evaluations with the same dataset can be retried.",
                        409,
                    )
            check_capacity(connection)
            existing = connection.execute(
                "SELECT manifest_json FROM evaluation_datasets WHERE sha256=?",
                (manifest["sha256"],),
            ).fetchone()
            if existing and json.loads(existing[0]) != manifest:
                raise ServiceError(
                    "EVALUATION_UNAVAILABLE",
                    "Stored dataset metadata does not match the bundled version.",
                    409,
                )
            if not existing:
                if (
                    connection.execute("SELECT count(*) FROM evaluation_datasets").fetchone()[0]
                    >= MAX_DATASETS
                ):
                    raise ServiceError(
                        "EVALUATION_DATASET_LIMIT",
                        "At most 100 dataset versions may be retained. Delete unneeded evaluations first.",
                        409,
                    )
                connection.execute(
                    "INSERT INTO evaluation_datasets VALUES (?, ?, ?, ?, ?)",
                    (
                        manifest["sha256"],
                        manifest["id"],
                        manifest["version"],
                        json.dumps(manifest),
                        now(),
                    ),
                )
            connection.execute(
                """INSERT INTO evaluation_jobs
                (id,dataset_sha256,status,split,options_json,backend_version,matching_policy,total_cases,request_hash,idempotency_hash,retry_of,created_at)
                VALUES (?,?,'queued',?,?,?,?,?,?,?,?,?)""",
                (
                    identifier,
                    manifest["sha256"],
                    options["split"],
                    json.dumps(options),
                    __version__,
                    MATCHING_POLICY,
                    count,
                    request_hash,
                    fingerprint(key) if key else None,
                    retry_of,
                    now(),
                ),
            )
            connection.commit()
        return self.get(identifier)

    def list(self, limit=20, offset=0, dataset_id=None, status=None, split=None):
        clauses, parameters = [], []
        for expression, value in (("d.id", dataset_id), ("e.status", status), ("e.split", split)):
            if value is not None:
                clauses.append(expression + "=?")
                parameters.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            total = connection.execute(
                "SELECT count(*) FROM evaluation_jobs e JOIN evaluation_datasets d ON e.dataset_sha256=d.sha256"
                + where,
                parameters,
            ).fetchone()[0]
            rows = connection.execute(
                SUMMARY_SELECT + where + " ORDER BY e.created_at DESC,e.id DESC LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            ).fetchall()
            return dict(
                items=[self.record(row, detail=False) for row in rows],
                total=total,
                limit=limit,
                offset=offset,
            )

    def claim(self):
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            identifier = next_job(connection, "evaluation")
            if identifier is None:
                return None
            connection.execute(
                "UPDATE evaluation_jobs SET status='running',stage='evaluating',started_at=? WHERE id=?",
                (now(), identifier),
            )
            connection.commit()
        return self.get(identifier)

    def progress(self, identifier, processed, total):
        with self.database.connection() as connection:
            connection.execute(
                "UPDATE evaluation_jobs SET processed_cases=? WHERE id=? AND status='running' AND total_cases=?",
                (processed, identifier, total),
            )

    def recover(self):
        with self.database.connection() as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] < 8:
                return
            connection.execute(
                """UPDATE evaluation_jobs SET
                status=CASE WHEN cancel_requested=1 THEN 'cancelled' ELSE 'interrupted' END,
                stage=NULL,finished_at=?,result_json=NULL,
                error_code=CASE WHEN cancel_requested=1 THEN NULL ELSE 'SERVICE_RESTARTED' END,
                error_message=CASE WHEN cancel_requested=1 THEN NULL ELSE 'Evaluation was interrupted. Retry explicitly.' END
                WHERE status='running'""",
                (now(),),
            )

    def cancel(self, identifier):
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM evaluation_jobs WHERE id=?", (identifier,)
            ).fetchone()
            if row is None:
                raise ServiceError("EVALUATION_NOT_FOUND", "Evaluation job not found.", 404)
            if row[0] == "queued":
                connection.execute(
                    "UPDATE evaluation_jobs SET status='cancelled',cancel_requested=1,finished_at=? WHERE id=?",
                    (now(), identifier),
                )
            elif row[0] == "running":
                connection.execute(
                    "UPDATE evaluation_jobs SET cancel_requested=1 WHERE id=?", (identifier,)
                )
            connection.commit()
        return self.get(identifier)

    def finish(self, identifier, status, *, result=None, error_code=None, error_message=None):
        if status not in TERMINAL:
            raise ValueError("A terminal evaluation status is required")
        if result is not None:
            job = self.get(identifier)
            try:
                result = checked_report(result, job)
            except (ValidationError, ValueError, KeyError, TypeError) as error:
                raise ServiceError(
                    "EVALUATION_RESULT_INVALID", "The evaluation report failed validation.", 409
                ) from error
        if status == "completed" and (not result or result["status"] != "completed"):
            raise ServiceError(
                "EVALUATION_RESULT_INVALID",
                "A completed evaluation requires a completed report.",
                409,
            )
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status,cancel_requested FROM evaluation_jobs WHERE id=?", (identifier,)
            ).fetchone()
            if not row or row["status"] != "running":
                return
            if row["cancel_requested"]:
                status, error_code, error_message = "cancelled", None, None
                if result and result["status"] != "cancelled":
                    result = None
            if status == "interrupted":
                result = None
            connection.execute(
                "UPDATE evaluation_jobs SET status=?,stage=NULL,finished_at=?,result_json=?,error_code=?,error_message=? WHERE id=?",
                (
                    status,
                    now(),
                    json.dumps(result) if result else None,
                    error_code,
                    error_message,
                    identifier,
                ),
            )
            connection.commit()

    def delete(self, identifier):
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status,dataset_sha256 FROM evaluation_jobs WHERE id=?", (identifier,)
            ).fetchone()
            if row is None:
                raise ServiceError("EVALUATION_NOT_FOUND", "Evaluation job not found.", 404)
            if row["status"] not in TERMINAL:
                raise ServiceError(
                    "EVALUATION_ACTIVE", "Cancel the evaluation and wait before deleting it.", 409
                )
            connection.execute("DELETE FROM evaluation_jobs WHERE id=?", (identifier,))
            deleted = connection.execute(
                "DELETE FROM evaluation_datasets WHERE sha256=? AND NOT EXISTS (SELECT 1 FROM evaluation_jobs WHERE dataset_sha256=?)",
                (row["dataset_sha256"], row["dataset_sha256"]),
            ).rowcount
            connection.commit()
            return dict(deleted_evaluations=1, deleted_datasets=deleted)
