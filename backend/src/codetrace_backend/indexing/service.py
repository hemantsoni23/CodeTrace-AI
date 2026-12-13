import asyncio
import threading
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query

from ..context_models import ContextPreview
from ..errors import ServiceError
from ..jobs_store import RETRYABLE, fingerprint
from ..repositories import repository_error
from ..reviews import encoded_response
from ..schemas import ContextPreviewCreate
from .reader import manifest
from .schemas import (
    IndexCreate,
    IndexDeletion,
    IndexedFileDetail,
    IndexedFilePage,
    IndexedSource,
    IndexJob,
    IndexStatus,
    SearchPage,
)
from .search import IndexSearch
from .source import IndexedSourceReader


class IndexService:
    def __init__(self, store, repositories, worker):
        self.store, self.repositories, self.worker = store, repositories, worker

    async def submit(self, repository_id, payload, key, retry_of=None):
        options = payload.model_dump(mode="json")
        request_hash = fingerprint(
            dict(repository_id=repository_id, options=options, retry_of=retry_of)
        )
        replay = await asyncio.to_thread(self.store.replay, key, request_hash)
        if replay:
            return replay
        if self.worker.stopping:
            raise ServiceError(
                "SERVICE_STOPPING", "The service is stopping; start it before indexing.", 503
            )
        record = await asyncio.to_thread(self.repositories.database.get, repository_id)

        def validate():
            from codetrace.errors import ReviewError

            try:
                repository = self.repositories.open_repository(record)
                if options["untracked_paths"]:
                    manifest(repository, options["untracked_paths"])
            except ReviewError as error:
                raise repository_error(error) from error

        await asyncio.to_thread(validate)
        job = await asyncio.to_thread(
            self.store.create, record, options, key, request_hash, retry_of
        )
        self.worker.wakeup.set()
        return job

    async def cancel(self, identifier):
        job = await asyncio.to_thread(self.store.cancel, identifier)
        if (
            self.worker.current_kind == "index"
            and self.worker.current_job == identifier
            and job["status"] == "running"
        ):
            self.worker.cancel_flag.set()
        return job

    async def retry(self, identifier, key):
        previous = await asyncio.to_thread(self.store.get, identifier)
        if previous["status"] not in RETRYABLE:
            raise ServiceError(
                "JOB_NOT_RETRYABLE",
                "Only failed, cancelled or interrupted index jobs can be retried.",
                409,
            )
        return await self.submit(
            previous["repository_id"],
            IndexCreate.model_validate(previous["options"]),
            key,
            identifier,
        )


def index_router(service, authenticate, authenticate_write):
    router = APIRouter(prefix="/api/v1", tags=["indexing"])
    Key = Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=8, max_length=128, pattern="^[A-Za-z0-9_-]+$"),
    ]

    @router.post(
        "/repositories/{repository_id}/index",
        response_model=IndexJob,
        status_code=202,
        dependencies=[Depends(authenticate_write)],
    )
    async def start_index(repository_id: UUID, payload: IndexCreate, idempotency_key: Key = None):
        return encoded_response(
            await service.submit(str(repository_id), payload, idempotency_key), IndexJob, 202
        )

    @router.get(
        "/repositories/{repository_id}/index",
        response_model=IndexStatus,
        dependencies=[Depends(authenticate)],
    )
    async def index_status(repository_id: UUID):
        return await asyncio.to_thread(service.store.status, str(repository_id))

    @router.delete(
        "/repositories/{repository_id}/index",
        response_model=IndexDeletion,
        dependencies=[Depends(authenticate_write)],
    )
    async def clear_index(repository_id: UUID):
        return await asyncio.to_thread(service.store.clear, str(repository_id))

    @router.get(
        "/repositories/{repository_id}/index/files",
        response_model=IndexedFilePage,
        dependencies=[Depends(authenticate)],
    )
    async def index_files(
        repository_id: UUID,
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0, le=100000),
    ):
        return encoded_response(
            await asyncio.to_thread(service.store.files, str(repository_id), limit, offset),
            IndexedFilePage,
        )

    @router.get(
        "/repositories/{repository_id}/index/file",
        response_model=IndexedFileDetail,
        dependencies=[Depends(authenticate)],
    )
    async def index_file(repository_id: UUID, path: str = Query(min_length=1, max_length=4096)):
        return encoded_response(
            await asyncio.to_thread(service.store.detail, str(repository_id), path),
            IndexedFileDetail,
        )

    @router.get(
        "/index-jobs/{job_id}", response_model=IndexJob, dependencies=[Depends(authenticate)]
    )
    async def index_job(job_id: UUID):
        return encoded_response(await asyncio.to_thread(service.store.get, str(job_id)), IndexJob)

    @router.post(
        "/index-jobs/{job_id}/cancel",
        response_model=IndexJob,
        dependencies=[Depends(authenticate_write)],
    )
    async def cancel_index(job_id: UUID):
        return encoded_response(await service.cancel(str(job_id)), IndexJob)

    @router.post(
        "/index-jobs/{job_id}/retry",
        response_model=IndexJob,
        status_code=202,
        dependencies=[Depends(authenticate_write)],
    )
    async def retry_index(job_id: UUID, idempotency_key: Key = None):
        return encoded_response(await service.retry(str(job_id), idempotency_key), IndexJob, 202)

    @router.get(
        "/repositories/{repository_id}/search",
        response_model=SearchPage,
        dependencies=[Depends(authenticate)],
    )
    async def search_index(
        repository_id: UUID,
        q: str = Query(min_length=1, max_length=200),
        kind: Literal["all", "filename", "symbol", "lexical"] = "all",
        limit: int = Query(20, ge=1, le=50),
        offset: int = Query(0, ge=0, le=100000),
    ):
        return encoded_response(
            await asyncio.to_thread(
                IndexSearch(service.store).search, str(repository_id), q, kind, limit, offset
            ),
            SearchPage,
        )

    @router.get(
        "/repositories/{repository_id}/source",
        response_model=IndexedSource,
        dependencies=[Depends(authenticate)],
    )
    async def indexed_source(
        repository_id: UUID,
        generation_id: UUID,
        path: str = Query(min_length=1, max_length=4096),
        content_hash: str = Query(pattern="^[0-9a-f]{64}$"),
        line_start: int = Query(1, ge=1, le=1000000),
        line_end: int = Query(80, ge=1, le=1000000),
    ):
        return encoded_response(
            await asyncio.to_thread(
                IndexedSourceReader(service.store, service.repositories).read,
                str(repository_id),
                str(generation_id),
                path,
                content_hash,
                line_start,
                line_end,
            ),
            IndexedSource,
        )

    @router.post(
        "/repositories/{repository_id}/context/preview",
        response_model=ContextPreview,
        dependencies=[Depends(authenticate_write)],
    )
    async def preview_context(repository_id: UUID, payload: ContextPreviewCreate):
        cancel = threading.Event()
        try:
            snapshot = await service.repositories.snapshot(
                str(repository_id),
                payload.scope,
                payload.paths,
                payload.snapshot_hash,
                lambda: None,
            )
            context, _, _, selection = await asyncio.to_thread(
                service.worker.context.prepare,
                str(repository_id),
                snapshot,
                payload.context,
                payload.max_bytes,
                cancel,
            )
            return encoded_response(
                dict(
                    repository_id=str(repository_id),
                    scope=snapshot["scope"],
                    snapshot_hash=snapshot["snapshot_hash"],
                    selection=selection,
                    model_input=context,
                ),
                ContextPreview,
            )
        finally:
            cancel.set()

    return router
