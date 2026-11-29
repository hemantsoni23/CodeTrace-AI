import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends

from .errors import ServiceError
from .schemas import (
    FeedbackUpdate,
    FindingFeedback,
    HistoryDeletion,
    JobFeedback,
    RetentionSettings,
)
from .storage import Database, now


class HistoryStore:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def require_job(connection, identifier):
        row = connection.execute("SELECT status FROM jobs WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ServiceError("JOB_NOT_FOUND", "Review job not found.", 404)
        return row

    def feedback(self, job_id: str) -> dict:
        with self.database.connection() as connection:
            connection.execute("BEGIN")
            self.require_job(connection, job_id)
            rows = connection.execute(
                """SELECT ff.* FROM finding_feedback ff JOIN findings f ON f.id=ff.finding_id
                   WHERE f.job_id=? ORDER BY ff.finding_id""",
                (job_id,),
            ).fetchall()
            return {"job_id": job_id, "items": [dict(row) for row in rows]}

    def set_feedback(self, job_id: str, finding_id: str, rating: str) -> dict:
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_job(connection, job_id)
            if not connection.execute(
                "SELECT 1 FROM findings WHERE id=? AND job_id=?", (finding_id, job_id)
            ).fetchone():
                raise ServiceError(
                    "FINDING_NOT_FOUND", "Finding does not belong to this review.", 404
                )
            stamp = now()
            connection.execute(
                """INSERT INTO finding_feedback VALUES (?, ?, ?)
                   ON CONFLICT(finding_id) DO UPDATE SET rating=excluded.rating, updated_at=excluded.updated_at""",
                (finding_id, rating, stamp),
            )
            connection.commit()
            return {"finding_id": finding_id, "rating": rating, "updated_at": stamp}

    @staticmethod
    def deletion_result(connection, deleted, repository_id=None):
        query = "SELECT count(*) FROM jobs WHERE status IN ('queued','running')"
        params = ()
        if repository_id:
            query += " AND repository_id=?"
            params = (repository_id,)
        return {
            "deleted_jobs": deleted,
            "pending_jobs": connection.execute(query, params).fetchone()[0],
        }

    def delete(self, identifier: str | None = None, repository_id: str | None = None) -> dict:
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if identifier:
                if self.require_job(connection, identifier)["status"] in {"queued", "running"}:
                    raise ServiceError(
                        "JOB_ACTIVE",
                        "Cancel the review and wait for a terminal status before deleting it.",
                        409,
                    )
                cursor = connection.execute("DELETE FROM jobs WHERE id=?", (identifier,))
            else:
                query = "DELETE FROM jobs WHERE status NOT IN ('queued','running')"
                cursor = connection.execute(
                    query + (" AND repository_id=?" if repository_id else ""),
                    (repository_id,) if repository_id else (),
                )
            result = self.deletion_result(connection, cursor.rowcount, repository_id)
            connection.commit()
            return result

    def retention(self) -> dict:
        with self.database.connection() as connection:
            return dict(
                connection.execute(
                    "SELECT max_age_days, max_terminal_jobs FROM history_retention WHERE singleton=1"
                ).fetchone()
            )

    def set_retention(self, settings: RetentionSettings) -> dict:
        with self.database.connection() as connection:
            connection.execute(
                "UPDATE history_retention SET max_age_days=?, max_terminal_jobs=? WHERE singleton=1",
                (settings.max_age_days, settings.max_terminal_jobs),
            )
        return settings.model_dump()

    def prune(self) -> dict:
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            policy = connection.execute(
                "SELECT * FROM history_retention WHERE singleton=1"
            ).fetchone()
            rows = connection.execute(
                "SELECT id, COALESCE(finished_at, created_at) AS finished FROM jobs WHERE status NOT IN ('queued','running') ORDER BY finished DESC, created_at DESC, id DESC"
            ).fetchall()
            cutoff = (
                (datetime.now(timezone.utc) - timedelta(days=policy["max_age_days"])).isoformat()
                if policy["max_age_days"]
                else None
            )
            identifiers = [
                row["id"]
                for index, row in enumerate(rows)
                if (cutoff and row["finished"] < cutoff)
                or (
                    policy["max_terminal_jobs"] is not None and index >= policy["max_terminal_jobs"]
                )
            ]
            connection.executemany(
                "DELETE FROM jobs WHERE id=?", ((identifier,) for identifier in identifiers)
            )
            result = self.deletion_result(connection, len(identifiers))
            connection.commit()
            return result


def history_router(store: HistoryStore, authenticate, authenticate_write):
    router = APIRouter(prefix="/api/v1", tags=["history"])

    @router.get(
        "/jobs/{job_id}/feedback", response_model=JobFeedback, dependencies=[Depends(authenticate)]
    )
    async def feedback(job_id: UUID):
        return await asyncio.to_thread(store.feedback, str(job_id))

    @router.put(
        "/jobs/{job_id}/findings/{finding_id}/feedback",
        response_model=FindingFeedback,
        dependencies=[Depends(authenticate_write)],
    )
    async def set_feedback(job_id: UUID, finding_id: UUID, payload: FeedbackUpdate):
        return await asyncio.to_thread(
            store.set_feedback, str(job_id), str(finding_id), payload.rating
        )

    @router.delete(
        "/jobs/{job_id}", response_model=HistoryDeletion, dependencies=[Depends(authenticate_write)]
    )
    async def delete_job(job_id: UUID):
        return await asyncio.to_thread(store.delete, str(job_id))

    @router.delete(
        "/jobs", response_model=HistoryDeletion, dependencies=[Depends(authenticate_write)]
    )
    async def clear_history(repository_id: UUID | None = None):
        return await asyncio.to_thread(
            store.delete, repository_id=str(repository_id) if repository_id else None
        )

    @router.get(
        "/history/retention", response_model=RetentionSettings, dependencies=[Depends(authenticate)]
    )
    async def retention():
        return await asyncio.to_thread(store.retention)

    @router.put(
        "/history/retention",
        response_model=RetentionSettings,
        dependencies=[Depends(authenticate_write)],
    )
    async def set_retention(payload: RetentionSettings):
        return await asyncio.to_thread(store.set_retention, payload)

    @router.post(
        "/history/prune", response_model=HistoryDeletion, dependencies=[Depends(authenticate_write)]
    )
    async def prune():
        return await asyncio.to_thread(store.prune)

    return router
