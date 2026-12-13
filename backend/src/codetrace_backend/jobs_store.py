import hashlib
import json
from uuid import uuid4

from .context_models import ContextOptions
from .errors import ServiceError
from .storage import Database, now

MAX_PENDING = 100
MAX_JOBS = 1000
TERMINAL = {"completed", "failed", "cancelled", "interrupted"}
RETRYABLE = {"failed", "cancelled", "interrupted"}


def fingerprint(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def queue_sources(connection):
    sources = [("jobs", "review"), ("index_jobs", "index")]
    if connection.execute("PRAGMA user_version").fetchone()[0] >= 8:
        sources.append(("evaluation_jobs", "evaluation"))
    return sources


def check_capacity(connection) -> None:
    sources = " UNION ALL ".join(
        f"SELECT status FROM {table}" for table, _ in queue_sources(connection)
    )
    total, pending = connection.execute(
        "SELECT count(*),coalesce(sum(status IN ('queued','running')),0) FROM (" + sources + ")"
    ).fetchone()
    if total >= MAX_JOBS:
        raise ServiceError(
            "JOB_LIMIT",
            "The 1,000-job limit is reached. Clear unneeded finished review, index or evaluation history.",
            409,
        )
    if pending >= MAX_PENDING:
        raise ServiceError("QUEUE_FULL", "At most 100 jobs may be queued or running.", 409)


def next_job(connection, kind: str) -> str | None:
    sources = queue_sources(connection)
    active = connection.execute(
        " UNION ALL ".join(f"SELECT 1 FROM {table} WHERE status='running'" for table, _ in sources)
        + " LIMIT 1"
    ).fetchone()
    if active:
        return None
    queued = " UNION ALL ".join(
        f"SELECT id,'{label}' AS kind,created_at FROM {table} WHERE status='queued'"
        for table, label in sources
    )
    first = connection.execute(
        "SELECT id,kind FROM (" + queued + ") ORDER BY created_at,id,kind LIMIT 1"
    ).fetchone()
    return first["id"] if first and first["kind"] == kind else None


class JobStore:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def record(row) -> dict:
        value = dict(row)
        for field in ("paths", "limits", "exclusions"):
            value[field] = json.loads(value.pop(f"{field}_json"))
        value["local_model"] = json.loads(value.pop("provider_options_json", None) or "null")
        value["context"] = json.loads(
            value.pop("context_options_json", None) or ContextOptions().model_dump_json()
        )
        value.setdefault("provider", "deterministic")
        provider_stage = value.pop("provider_stage", None)
        if value["status"] == "running" and provider_stage:
            value["stage"] = provider_stage
        encoded = value.pop("result_json")
        value["result"] = json.loads(encoded) if encoded else None
        value["cancel_requested"] = bool(value["cancel_requested"])
        value.pop("request_hash")
        value.pop("idempotency_hash")
        return value

    def get(self, identifier: str) -> dict:
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise ServiceError("JOB_NOT_FOUND", "Review job not found.", 404)
            value = self.record(row)
            if value["result"] is not None:
                value["result"]["findings"] = [
                    json.loads(item[0])
                    for item in connection.execute(
                        "SELECT payload_json FROM findings WHERE job_id=? ORDER BY rowid",
                        (identifier,),
                    )
                ]
            return value

    def replay(self, key: str | None, request_hash: str) -> dict | None:
        if key is None:
            return None
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT id, request_hash FROM jobs WHERE idempotency_hash=?", (fingerprint(key),)
            ).fetchone()
        if row is None:
            return None
        if row["request_hash"] != request_hash:
            raise ServiceError(
                "IDEMPOTENCY_CONFLICT", "This idempotency key belongs to another request.", 409
            )
        return self.get(row["id"])

    def create(
        self,
        payload: dict,
        snapshot: dict,
        record: dict,
        key: str | None,
        request_hash: str,
        retry_of: str | None = None,
    ) -> dict:
        identifier = str(uuid4())
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if key is not None:
                old = connection.execute(
                    "SELECT id, request_hash FROM jobs WHERE idempotency_hash=?",
                    (fingerprint(key),),
                ).fetchone()
                if old:
                    if old["request_hash"] != request_hash:
                        raise ServiceError(
                            "IDEMPOTENCY_CONFLICT", "This key belongs to another request.", 409
                        )
                    return self.get(old["id"])
            if not connection.execute(
                "SELECT id FROM repositories WHERE id=?", (payload["repository_id"],)
            ).fetchone():
                raise ServiceError(
                    "REPOSITORY_NOT_FOUND", "Repository registration not found.", 404
                )
            if retry_of:
                parent = connection.execute(
                    "SELECT status FROM jobs WHERE id=?", (retry_of,)
                ).fetchone()
                if not parent or parent[0] not in RETRYABLE:
                    raise ServiceError(
                        "JOB_NOT_RETRYABLE",
                        "Only failed, cancelled, or interrupted jobs can be retried.",
                        409,
                    )
            check_capacity(connection)
            connection.execute(
                """INSERT INTO jobs (id, repository_id, kind, status, scope, paths_json,
                   snapshot_hash, base_ref, limits_json, exclusions_json, request_hash,
                   idempotency_hash, retry_of, created_at, provider, provider_options_json, context_options_json)
                   VALUES (?, ?, 'review', 'queued', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    identifier,
                    payload["repository_id"],
                    payload["scope"],
                    json.dumps(payload["paths"]),
                    snapshot["snapshot_hash"],
                    snapshot["base_ref"],
                    json.dumps(record["limits"]),
                    json.dumps(record["exclusions"]),
                    request_hash,
                    fingerprint(key) if key else None,
                    retry_of,
                    now(),
                    payload.get("provider", "deterministic"),
                    json.dumps(payload["local_model"]) if payload.get("local_model") else None,
                    json.dumps(payload.get("context", ContextOptions().model_dump())),
                ),
            )
            connection.commit()
        return self.get(identifier)

    def list(
        self,
        limit: int,
        offset: int,
        repository_id: str | None,
        status: str | None,
        scope: str | None = None,
        created_from: str | None = None,
        created_before: str | None = None,
    ) -> dict:
        clauses, parameters = [], []
        if repository_id:
            clauses.append("repository_id=?")
            parameters.append(repository_id)
        if status:
            clauses.append("status=?")
            parameters.append(status)
        for column, operator, value in (
            ("scope", "=", scope),
            ("created_at", ">=", created_from),
            ("created_at", "<", created_before),
        ):
            if value is not None:
                clauses.append(f"{column}{operator}?")
                parameters.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            total = connection.execute("SELECT count(*) FROM jobs" + where, parameters).fetchone()[
                0
            ]
            rows = connection.execute(
                "SELECT * FROM jobs"
                + where
                + " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            ).fetchall()
            return {
                "items": [self.record(row) for row in rows],
                "total": total,
                "limit": limit,
                "offset": offset,
            }

    def recover(self) -> None:
        with self.database.connection() as connection:
            connection.execute(
                """UPDATE jobs SET status=CASE WHEN cancel_requested=1 THEN 'cancelled' ELSE 'interrupted' END,
                   stage=NULL, provider_stage=NULL, finished_at=?, error_code=CASE WHEN cancel_requested=1 THEN NULL ELSE 'SERVICE_RESTARTED' END,
                   error_message=CASE WHEN cancel_requested=1 THEN NULL ELSE 'Execution was interrupted by service restart. Retry explicitly.' END
                   WHERE status='running'""",
                (now(),),
            )

    def claim(self) -> dict | None:
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            identifier = next_job(connection, "review")
            if identifier is None:
                return None
            connection.execute(
                "UPDATE jobs SET status='running', stage='collecting_context', started_at=? WHERE id=?",
                (now(), identifier),
            )
            connection.commit()
        try:
            return self.get(identifier)
        except ServiceError as error:
            if error.code == "JOB_NOT_FOUND":
                return None
            raise

    def stage(self, identifier: str, stage: str) -> None:
        with self.database.connection() as connection:
            connection.execute(
                "UPDATE jobs SET stage=?, provider_stage=? WHERE id=? AND status='running'",
                (
                    "running_checks" if stage == "waiting_for_model" else stage,
                    "waiting_for_model" if stage == "waiting_for_model" else None,
                    identifier,
                ),
            )

    def cancel(self, identifier: str) -> dict:
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT status FROM jobs WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise ServiceError("JOB_NOT_FOUND", "Review job not found.", 404)
            if row[0] == "queued":
                connection.execute(
                    "UPDATE jobs SET status='cancelled', cancel_requested=1, finished_at=? WHERE id=?",
                    (now(), identifier),
                )
            elif row[0] == "running":
                connection.execute("UPDATE jobs SET cancel_requested=1 WHERE id=?", (identifier,))
            connection.commit()
        return self.get(identifier)

    def finish(
        self,
        identifier: str,
        status: str,
        *,
        result: dict | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status, cancel_requested FROM jobs WHERE id=?", (identifier,)
            ).fetchone()
            if row is None or row["status"] != "running":
                return
            if row["cancel_requested"]:
                status, result, error_code, error_message = "cancelled", None, None, None
            findings = result.get("findings", []) if result else []
            metadata = (
                {key: value for key, value in result.items() if key != "findings"}
                if result
                else None
            )
            connection.execute(
                """UPDATE jobs SET status=?, stage=NULL, provider_stage=NULL, finished_at=?, error_code=?, error_message=?, result_json=? WHERE id=?""",
                (
                    status,
                    now(),
                    error_code,
                    error_message,
                    json.dumps(metadata) if metadata else None,
                    identifier,
                ),
            )
            for finding in findings:
                connection.execute(
                    "INSERT INTO findings VALUES (?, ?, ?, ?)",
                    (finding["id"], identifier, finding["fingerprint"], json.dumps(finding)),
                )
            connection.commit()
