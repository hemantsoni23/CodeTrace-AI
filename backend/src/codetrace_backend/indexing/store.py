import json
from uuid import uuid4

from ..errors import ServiceError
from ..jobs_store import RETRYABLE, check_capacity, fingerprint, next_job
from ..storage import Database, now


class IndexStore:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def record(row):
        value = dict(row)
        for field in ("options", "exclusions", "result"):
            encoded = value.pop(field + "_json")
            value[field] = json.loads(encoded) if encoded else None
        value["cancel_requested"] = bool(value["cancel_requested"])
        value.pop("request_hash")
        value.pop("idempotency_hash")
        return value

    def get(self, identifier):
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM index_jobs WHERE id=?", (identifier,)
            ).fetchone()
            if row is None:
                raise ServiceError("INDEX_JOB_NOT_FOUND", "Index job not found.", 404)
            return self.record(row)

    def replay(self, key, request_hash):
        if key is None:
            return None
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT id, request_hash FROM index_jobs WHERE idempotency_hash=?",
                (fingerprint(key),),
            ).fetchone()
        if not row:
            return None
        if row["request_hash"] != request_hash:
            raise ServiceError(
                "IDEMPOTENCY_CONFLICT", "This index key belongs to another request.", 409
            )
        return self.get(row["id"])

    def create(self, repository, options, key, request_hash, retry_of=None):
        identifier = str(uuid4())
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            replay = self.replay(key, request_hash)
            if replay:
                return replay
            if not connection.execute(
                "SELECT 1 FROM repositories WHERE id=?", (repository["id"],)
            ).fetchone():
                raise ServiceError(
                    "REPOSITORY_NOT_FOUND", "Repository registration not found.", 404
                )
            if retry_of:
                parent = connection.execute(
                    "SELECT repository_id, status FROM index_jobs WHERE id=?", (retry_of,)
                ).fetchone()
                if (
                    not parent
                    or parent["status"] not in RETRYABLE
                    or parent["repository_id"] != repository["id"]
                ):
                    raise ServiceError(
                        "JOB_NOT_RETRYABLE", "Only unsuccessful index jobs can be retried.", 409
                    )
            check_capacity(connection)
            if connection.execute(
                "SELECT 1 FROM index_jobs WHERE repository_id=? AND status IN ('queued','running')",
                (repository["id"],),
            ).fetchone():
                raise ServiceError(
                    "INDEX_BUSY", "An index job for this repository is already pending.", 409
                )
            connection.execute(
                """INSERT INTO index_jobs
                (id, repository_id, status, options_json, exclusions_json, request_hash, idempotency_hash, retry_of, created_at)
                VALUES (?, ?, 'queued', ?, ?, ?, ?, ?, ?)""",
                (
                    identifier,
                    repository["id"],
                    json.dumps(options),
                    json.dumps(repository["exclusions"]),
                    request_hash,
                    fingerprint(key) if key else None,
                    retry_of,
                    now(),
                ),
            )
            connection.commit()
        return self.get(identifier)

    def claim(self):
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            identifier = next_job(connection, "index")
            if identifier is None:
                return None
            connection.execute(
                "UPDATE index_jobs SET status='running', stage='scanning', started_at=? WHERE id=?",
                (now(), identifier),
            )
            connection.commit()
        try:
            return self.get(identifier)
        except ServiceError as error:
            if error.code == "INDEX_JOB_NOT_FOUND":
                return None
            raise

    def recover(self):
        with self.database.connection() as connection:
            connection.execute(
                """UPDATE index_jobs SET
                status=CASE WHEN cancel_requested=1 THEN 'cancelled' ELSE 'interrupted' END,
                stage=NULL, finished_at=?,
                error_code=CASE WHEN cancel_requested=1 THEN NULL ELSE 'SERVICE_RESTARTED' END,
                error_message=CASE WHEN cancel_requested=1 THEN NULL ELSE 'Indexing was interrupted. Retry explicitly; the previous index remains available.' END
                WHERE status='running'""",
                (now(),),
            )

    def progress(self, identifier, processed, total, stage="parsing"):
        with self.database.connection() as connection:
            connection.execute(
                "UPDATE index_jobs SET processed_files=?, total_files=?, stage=? WHERE id=? AND status='running'",
                (processed, total, stage, identifier),
            )

    def cancel(self, identifier):
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM index_jobs WHERE id=?", (identifier,)
            ).fetchone()
            if row is None:
                raise ServiceError("INDEX_JOB_NOT_FOUND", "Index job not found.", 404)
            if row[0] == "queued":
                connection.execute(
                    "UPDATE index_jobs SET status='cancelled', cancel_requested=1, finished_at=? WHERE id=?",
                    (now(), identifier),
                )
            elif row[0] == "running":
                connection.execute(
                    "UPDATE index_jobs SET cancel_requested=1 WHERE id=?", (identifier,)
                )
            connection.commit()
        return self.get(identifier)

    @staticmethod
    def file(connection, repository_id, row):
        value = json.loads(row["summary_json"])
        value["imports"] = json.loads(row["imports_json"])
        value["references"] = json.loads(row["references_json"])
        value["terms"] = [
            dict(term=item[0], frequency=item[1])
            for item in connection.execute(
                "SELECT term, frequency FROM indexed_terms WHERE repository_id=? AND path=? ORDER BY frequency DESC, term",
                (repository_id, row["path"]),
            )
        ]
        value["symbols"] = [
            json.loads(item[0])
            for item in connection.execute(
                "SELECT payload_json FROM indexed_symbols WHERE repository_id=? AND path=? ORDER BY ordinal",
                (repository_id, row["path"]),
            )
        ]
        return value

    def cached(self, repository_id):
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            return {
                row["path"]: self.file(connection, repository_id, row)
                for row in connection.execute(
                    "SELECT * FROM indexed_files WHERE repository_id=? ORDER BY path",
                    (repository_id,),
                ).fetchall()
            }

    def finish(self, identifier, status, *, result=None, error_code=None, error_message=None):
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT repository_id, status, cancel_requested FROM index_jobs WHERE id=?",
                (identifier,),
            ).fetchone()
            if not row or row["status"] != "running":
                return
            if row["cancel_requested"]:
                status, result, error_code, error_message = "cancelled", None, None, None
            stamp = now()
            if result is not None:
                metadata, files = result
                repository_id = row["repository_id"]
                # Publish one complete generation; failure/cancellation never exposes staging rows.
                previous = {
                    item["path"]: item
                    for item in connection.execute(
                        "SELECT * FROM indexed_files WHERE repository_id=?", (repository_id,)
                    ).fetchall()
                }
                paths = {value["path"] for value in files}
                connection.executemany(
                    "DELETE FROM indexed_files WHERE repository_id=? AND path=?",
                    [(repository_id, path) for path in previous.keys() - paths],
                )
                for value in files:
                    summary = {
                        key: field
                        for key, field in value.items()
                        if key not in {"symbols", "imports", "references", "terms"}
                    }
                    summary_json, imports_json, references_json = (
                        json.dumps(summary),
                        json.dumps(value["imports"]),
                        json.dumps(value["references"]),
                    )
                    old = previous.get(value["path"])
                    if old and (
                        old["summary_json"],
                        old["imports_json"],
                        old["references_json"],
                    ) == (summary_json, imports_json, references_json):
                        continue
                    connection.execute(
                        "DELETE FROM indexed_files WHERE repository_id=? AND path=?",
                        (repository_id, value["path"]),
                    )
                    connection.execute(
                        "INSERT INTO indexed_files VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            repository_id,
                            value["path"],
                            value["content_hash"],
                            value["extractor_version"],
                            summary_json,
                            imports_json,
                            references_json,
                        ),
                    )
                    connection.executemany(
                        "INSERT INTO indexed_symbols VALUES (?, ?, ?, ?, ?, ?)",
                        [
                            (
                                repository_id,
                                value["path"],
                                ordinal,
                                symbol["name"],
                                symbol["qualified_name"],
                                json.dumps(symbol),
                            )
                            for ordinal, symbol in enumerate(value["symbols"])
                        ],
                    )
                    connection.executemany(
                        "INSERT INTO indexed_terms VALUES (?, ?, ?, ?)",
                        [
                            (repository_id, value["path"], term["term"], term["frequency"])
                            for term in value.get("terms", [])
                        ],
                    )
                connection.execute(
                    """INSERT INTO repository_indexes VALUES (?, ?, ?, ?)
                    ON CONFLICT(repository_id) DO UPDATE SET generation_id=excluded.generation_id, indexed_at=excluded.indexed_at, result_json=excluded.result_json""",
                    (repository_id, metadata["generation_id"], stamp, json.dumps(metadata)),
                )
            connection.execute(
                "UPDATE index_jobs SET status=?, stage=NULL, finished_at=?, result_json=?, error_code=?, error_message=? WHERE id=?",
                (
                    status,
                    stamp,
                    json.dumps(result[0]) if result else None,
                    error_code,
                    error_message,
                    identifier,
                ),
            )
            connection.commit()

    def status(self, repository_id):
        self.database.get(repository_id)
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            index = connection.execute(
                "SELECT * FROM repository_indexes WHERE repository_id=?", (repository_id,)
            ).fetchone()
            latest = connection.execute(
                "SELECT * FROM index_jobs WHERE repository_id=? ORDER BY created_at DESC, id DESC LIMIT 1",
                (repository_id,),
            ).fetchone()
            return dict(
                repository_id=repository_id,
                indexed_at=index["indexed_at"] if index else None,
                result=json.loads(index["result_json"]) if index else None,
                latest_job=self.record(latest) if latest else None,
            )

    def files(self, repository_id, limit, offset):
        self.database.get(repository_id)
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            generation = connection.execute(
                "SELECT generation_id FROM repository_indexes WHERE repository_id=?",
                (repository_id,),
            ).fetchone()
            total = connection.execute(
                "SELECT count(*) FROM indexed_files WHERE repository_id=?", (repository_id,)
            ).fetchone()[0]
            rows = connection.execute(
                "SELECT summary_json FROM indexed_files WHERE repository_id=? ORDER BY path LIMIT ? OFFSET ?",
                (repository_id, limit, offset),
            ).fetchall()
            return dict(
                repository_id=repository_id,
                generation_id=generation[0] if generation else None,
                items=[json.loads(row[0]) for row in rows],
                total=total,
                limit=limit,
                offset=offset,
            )

    def detail(self, repository_id, path):
        self.database.get(repository_id)
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            row = connection.execute(
                "SELECT * FROM indexed_files WHERE repository_id=? AND path=?",
                (repository_id, path),
            ).fetchone()
            if not row:
                raise ServiceError(
                    "INDEX_FILE_NOT_FOUND",
                    "File metadata is not present in the current index generation.",
                    404,
                )
            generation = connection.execute(
                "SELECT generation_id FROM repository_indexes WHERE repository_id=?",
                (repository_id,),
            ).fetchone()
            return {
                **self.file(connection, repository_id, row),
                "repository_id": repository_id,
                "generation_id": generation[0],
            }

    def clear(self, repository_id):
        self.database.get(repository_id)
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM index_jobs WHERE repository_id=? AND status IN ('queued','running')",
                (repository_id,),
            ).fetchone():
                raise ServiceError(
                    "INDEX_BUSY",
                    "Cancel pending indexing and wait before clearing index data.",
                    409,
                )
            files = connection.execute(
                "DELETE FROM indexed_files WHERE repository_id=?", (repository_id,)
            ).rowcount
            connection.execute(
                "DELETE FROM repository_indexes WHERE repository_id=?", (repository_id,)
            )
            jobs = connection.execute(
                "DELETE FROM index_jobs WHERE repository_id=?", (repository_id,)
            ).rowcount
            connection.commit()
        return dict(deleted_files=files, deleted_jobs=jobs)
