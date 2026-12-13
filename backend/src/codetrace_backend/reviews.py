import asyncio
import logging
import threading
import time
from datetime import timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import AwareDatetime

from .context_models import ContextOptions
from .errors import ServiceError
from .evaluation.executor import EvaluationExecutor
from .evaluation.store import EvaluationStore
from .history import HistoryStore
from .indexing.builder import IndexBuilder
from .indexing.store import IndexStore
from .jobs_store import RETRYABLE, JobStore, fingerprint
from .providers import provider_for
from .repositories import MAX_RESPONSE_BYTES, RepositoryService
from .review_context import ReviewContext
from .review_rules import ReviewCancelled, checkpoint
from .schemas import JobPage, JobStatus, ReviewCreate, ReviewJob
from .storage import now

log = logging.getLogger(__name__)
MAINTENANCE_INTERVAL = 60
SAFE_JOB_ERRORS = {
    "CONTEXT_TIMEOUT": "Context selection exceeded its cooperative deadline. No model call was made.",
    "MODEL_TIMEOUT": "The local-model deadline expired. No fallback or partial findings were retained.",
    "MODEL_OUTPUT_INVALID": "Model output failed schema or supplied-evidence validation after at most one retry.",
    "MODEL_RUNTIME_UNAVAILABLE": "Local runtime unavailable. Start it explicitly and inspect readiness.",
    "MODEL_RUNTIME_INVALID": "Local runtime returned invalid, encoded, or oversized data.",
    "MODEL_RUNTIME_ERROR": "Local runtime rejected the request. Check its selected model and readiness.",
    "MODEL_NOT_AVAILABLE": "Selected installed local model is unavailable. No download or fallback was performed.",
    "MODEL_NOT_LOCAL": "Selected runtime metadata does not identify a supported local model.",
    "SNAPSHOT_CHANGED": "Saved inputs changed after submission. Retry to capture a new snapshot.",
    "REPOSITORY_NOT_FOUND": "The repository registration is unavailable.",
    "REPOSITORY_UNAVAILABLE": "The registered repository is unavailable.",
    "REPOSITORY_IDENTITY_CHANGED": "Repository identity changed; register the trusted root again.",
    "BUSY": "Another inspection occupied the reader. Retry explicitly.",
    "GIT_TIMEOUT": "Git collection timed out. Check the repository before retrying.",
    "GIT_UNAVAILABLE": "Git is unavailable to the backend.",
    "GIT_ERROR": "Git could not collect the selected inputs.",
    "LIMIT_EXCEEDED": "The selected inputs exceeded collection limits.",
    "FINDING_VALIDATION_FAILED": "A rule returned invalid evidence; no findings were retained.",
}


class ReviewWorker:
    def __init__(self, store: JobStore, repositories: RepositoryService):
        self.store, self.repositories = store, repositories
        self.index_store = IndexStore(store.database)
        self.evaluation_store = EvaluationStore(store.database)
        self.evaluator = EvaluationExecutor(self.evaluation_store)
        self.indexer = IndexBuilder(self.index_store, repositories)
        self.context = ReviewContext(self.index_store, repositories)
        self.wakeup = asyncio.Event()
        self.stopping = False
        self.unavailable = False
        self.current_job: str | None = None
        self.current_kind: str | None = None
        self.cancel_flag = threading.Event()
        self.task: asyncio.Task | None = None

    async def start(self, *, enabled: bool = True) -> None:
        await asyncio.to_thread(self.store.recover)
        await asyncio.to_thread(self.index_store.recover)
        await asyncio.to_thread(self.evaluation_store.recover)
        await asyncio.to_thread(HistoryStore(self.store.database).prune)
        if enabled:
            self.task = asyncio.create_task(self.run(), name="codetrace-review-worker")

    async def close(self) -> None:
        self.stopping = True
        self.cancel_flag.set()
        self.wakeup.set()
        if self.task:
            await asyncio.shield(self.task)

    async def run(self) -> None:
        next_prune = time.monotonic() + MAINTENANCE_INTERVAL
        while not self.stopping:
            self.wakeup.clear()
            try:
                if time.monotonic() >= next_prune:
                    await asyncio.to_thread(HistoryStore(self.store.database).prune)
                    next_prune = time.monotonic() + MAINTENANCE_INTERVAL
                if await self.process_one():
                    continue
            except Exception as error:
                self.unavailable = True
                log.error("Review worker storage/lifecycle failure (%s)", type(error).__name__)
            try:
                await asyncio.wait_for(self.wakeup.wait(), timeout=1 if self.unavailable else 0.25)
            except TimeoutError:
                pass

    async def process_one(self) -> bool:
        job = await asyncio.to_thread(self.store.claim)
        kind = "review"
        if job is None:
            kind = "index"
            job = await asyncio.to_thread(self.index_store.claim)
        if job is None:
            kind = "evaluation"
            job = await asyncio.to_thread(self.evaluation_store.claim)
        if job is None:
            return False
        indexing, evaluating = kind == "index", kind == "evaluation"
        store = (
            self.evaluation_store if evaluating else self.index_store if indexing else self.store
        )
        self.current_kind = kind
        self.current_job = identifier = job["id"]
        self.cancel_flag = threading.Event()
        if self.stopping or job["cancel_requested"]:
            self.cancel_flag.set()
        try:
            latest = await asyncio.to_thread(store.get, identifier)
            if latest["cancel_requested"]:
                self.cancel_flag.set()
            checkpoint(self.cancel_flag)
            if evaluating:
                result = await asyncio.to_thread(self.evaluator.run, job, self.cancel_flag)
                await asyncio.to_thread(
                    store.finish,
                    identifier,
                    result=result,
                    **self.evaluator.outcome(result, self.stopping),
                )
                self.unavailable = False
                return True
            if indexing:
                result = await asyncio.to_thread(self.indexer.build, job, self.cancel_flag)
                checkpoint(self.cancel_flag)
                await asyncio.to_thread(store.finish, identifier, "completed", result=result)
                self.unavailable = False
                return True
            snapshot = await self.repositories.snapshot(
                job["repository_id"],
                job["scope"],
                job["paths"],
                job["snapshot_hash"],
                lambda: checkpoint(self.cancel_flag),
            )
            checkpoint(self.cancel_flag)

            async def stage(value):
                await asyncio.to_thread(self.store.stage, identifier, value)

            provider = provider_for(job)
            if job["provider"] == "local_model" and job["context"]["mode"] != "diff_only":
                prepared = await asyncio.to_thread(
                    self.context.prepare,
                    job["repository_id"],
                    snapshot,
                    ContextOptions.model_validate(job["context"]),
                    job["local_model"]["max_context_bytes"],
                    self.cancel_flag,
                )
                result = await provider.review(snapshot, self.cancel_flag, stage, prepared=prepared)
            else:
                result = await provider.review(snapshot, self.cancel_flag, stage)
            if result.get("context_selection") and result["context_selection"].get("related_files"):
                result["context_stale_at_completion"] = await asyncio.to_thread(
                    self.context.recheck,
                    job["repository_id"],
                    result["context_selection"],
                    self.cancel_flag,
                )
            checkpoint(self.cancel_flag)
            try:
                current = await self.repositories.snapshot(
                    job["repository_id"],
                    job["scope"],
                    job["paths"],
                    None,
                    lambda: checkpoint(self.cancel_flag),
                )
                result["stale_at_completion"] = current["snapshot_hash"] != job["snapshot_hash"]
                result["stale_checked_at"] = now()
            except ServiceError:
                result["limitations"].append(
                    "Inputs could not be rechecked at completion; current staleness is unknown."
                )
            checkpoint(self.cancel_flag)
            await asyncio.to_thread(self.store.finish, identifier, "completed", result=result)
            self.unavailable = False
        except ReviewCancelled:
            await asyncio.to_thread(
                store.finish,
                identifier,
                "interrupted" if self.stopping else "cancelled",
                error_code="SERVICE_STOPPED" if self.stopping else None,
                error_message="Service stopped before this review completed. Retry explicitly."
                if self.stopping
                else None,
            )
        except Exception as error:
            index_errors = (
                {
                    "INDEX_TIMEOUT": "Index deadline expired; the previous generation remains available.",
                    "INDEX_LIMIT": "Index bounds were exceeded. Narrow the configured limits.",
                    "INDEX_INPUTS_CHANGED": "Saved inputs changed while indexing. Retry explicitly.",
                    "INVALID_SELECTION": "An explicitly selected untracked path is no longer available.",
                }
                if indexing
                else {}
            )
            evaluation_errors = (
                {
                    "EVALUATION_DATASET_CHANGED": "The pinned dataset is unavailable or changed. Start a new evaluation explicitly.",
                    "EVALUATION_CONFIGURATION_CHANGED": "The evaluator version changed. Retry explicitly with the installed evaluator.",
                    "EVALUATION_RESULT_INVALID": "The evaluation report failed validation; no result was saved.",
                    "EVALUATION_REPORT_TOO_LARGE": "The evaluation report exceeded 4 MiB; no result was saved.",
                }
                if evaluating
                else {}
            )
            safe_errors = {**SAFE_JOB_ERRORS, **index_errors, **evaluation_errors}
            code = (
                error.code
                if isinstance(error, ServiceError) and error.code in safe_errors
                else "INDEX_FAILED"
                if indexing
                else "EVALUATION_FAILED"
                if evaluating
                else "REVIEW_FAILED"
            )
            message = safe_errors.get(
                code,
                "Indexing could not complete; the previous generation remains available."
                if indexing
                else "The evaluation could not complete; no result was saved."
                if evaluating
                else "The review could not complete. No partial findings were retained.",
            )
            await asyncio.to_thread(
                store.finish,
                identifier,
                "interrupted" if self.stopping else "failed",
                error_code="SERVICE_STOPPED" if self.stopping else code,
                error_message="Service stopped before this review completed. Retry explicitly."
                if self.stopping
                else message,
            )
        finally:
            self.current_job = None
            self.current_kind = None
        return True

    async def cancel(self, identifier: str) -> dict:
        job = await asyncio.to_thread(self.store.cancel, identifier)
        if (
            self.current_kind == "review"
            and self.current_job == identifier
            and job["status"] == "running"
        ):
            self.cancel_flag.set()
        return job


class ReviewService:
    def __init__(self, store: JobStore, repositories: RepositoryService, worker: ReviewWorker):
        self.store, self.repositories, self.worker = store, repositories, worker

    async def submit(
        self, payload: ReviewCreate, key: str | None, retry_of: str | None = None
    ) -> dict:
        value = payload.model_dump(mode="json")
        identity = dict(value)
        if identity["context"] == ContextOptions().model_dump():
            identity.pop("context")
        if identity["provider"] == "deterministic":
            identity.pop("provider")
            identity.pop("local_model")
        request_hash = fingerprint({"request": identity, "retry_of": retry_of})
        replay = await asyncio.to_thread(self.store.replay, key, request_hash)
        if replay:
            return replay
        if self.worker.stopping:
            raise ServiceError(
                "SERVICE_STOPPING",
                "The service is stopping; start it before submitting a review.",
                503,
            )
        record = await asyncio.to_thread(self.repositories.database.get, value["repository_id"])
        snapshot = await self.repositories.snapshot(
            value["repository_id"], value["scope"], value["paths"], value["snapshot_hash"]
        )
        job = await asyncio.to_thread(
            self.store.create, value, snapshot, record, key, request_hash, retry_of
        )
        self.worker.wakeup.set()
        return job

    async def retry(self, identifier: str, key: str | None) -> dict:
        previous = await asyncio.to_thread(self.store.get, identifier)
        if previous["status"] not in RETRYABLE:
            raise ServiceError(
                "JOB_NOT_RETRYABLE",
                "Only failed, cancelled, or interrupted reviews can be retried.",
                409,
            )
        return await self.submit(
            ReviewCreate(
                repository_id=previous["repository_id"],
                scope=previous["scope"],
                paths=previous["paths"],
                provider=previous["provider"],
                local_model=previous["local_model"],
                context=previous["context"],
            ),
            key,
            identifier,
        )


def encoded_response(payload: dict, model, status_code: int = 200) -> Response:
    encoded = model.model_validate(payload).model_dump_json().encode()
    if len(encoded) > MAX_RESPONSE_BYTES:
        raise ServiceError(
            "RESPONSE_TOO_LARGE", "Review response exceeds 4 MiB. Reduce the page size.", 413
        )
    return Response(encoded, media_type="application/json", status_code=status_code)


def review_router(service: ReviewService, authenticate, authenticate_write) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["reviews"])
    Key = Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=8, max_length=128, pattern="^[A-Za-z0-9_-]+$"),
    ]

    @router.post(
        "/reviews",
        response_model=ReviewJob,
        status_code=202,
        dependencies=[Depends(authenticate_write)],
    )
    async def submit_review(payload: ReviewCreate, idempotency_key: Key = None):
        return encoded_response(await service.submit(payload, idempotency_key), ReviewJob, 202)

    @router.get("/jobs", response_model=JobPage, dependencies=[Depends(authenticate)])
    async def jobs(
        limit: int = Query(20, ge=1, le=50),
        offset: int = Query(0, ge=0, le=100000),
        repository_id: UUID | None = None,
        status: JobStatus | None = None,
        scope: Literal["staged", "unstaged", "untracked"] | None = None,
        created_from: AwareDatetime | None = None,
        created_before: AwareDatetime | None = None,
    ):
        if created_from and created_before and created_from >= created_before:
            raise ServiceError("VALIDATION_ERROR", "created_from must precede created_before.", 422)
        page = await asyncio.to_thread(
            service.store.list,
            limit,
            offset,
            str(repository_id) if repository_id else None,
            status,
            scope,
            created_from.astimezone(timezone.utc).isoformat() if created_from else None,
            created_before.astimezone(timezone.utc).isoformat() if created_before else None,
        )
        return encoded_response(page, JobPage)

    @router.get("/jobs/{job_id}", response_model=ReviewJob, dependencies=[Depends(authenticate)])
    async def job(job_id: UUID):
        return encoded_response(await asyncio.to_thread(service.store.get, str(job_id)), ReviewJob)

    @router.post(
        "/jobs/{job_id}/cancel",
        response_model=ReviewJob,
        dependencies=[Depends(authenticate_write)],
    )
    async def cancel_job(job_id: UUID):
        return encoded_response(await service.worker.cancel(str(job_id)), ReviewJob)

    @router.post(
        "/jobs/{job_id}/retry",
        response_model=ReviewJob,
        status_code=202,
        dependencies=[Depends(authenticate_write)],
    )
    async def retry_job(job_id: UUID, idempotency_key: Key = None):
        return encoded_response(await service.retry(str(job_id), idempotency_key), ReviewJob, 202)

    return router
