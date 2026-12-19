import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query

from ..errors import ServiceError
from ..jobs_store import RETRYABLE, fingerprint
from ..reviews import encoded_response
from ..schemas import JobStatus
from .comparison import EvaluationComparison, EvaluationComparisonService
from .datasets import DATASETS, Identifier, dataset_summary, load_dataset
from .judgments import EvaluationJudgments
from .schemas import (
    DatasetDetail,
    DatasetPage,
    EvaluationCreate,
    EvaluationDeletion,
    EvaluationEvidence,
    EvaluationJob,
    EvaluationPage,
    JudgmentCreate,
    Split,
)


class EvaluationService:
    def __init__(self, store, worker):
        self.store, self.worker = store, worker

    async def submit(self, payload, key, retry_of=None):
        options = payload.model_dump(mode="json")
        identity = dict(options)
        if not identity["case_ids"]:
            identity.pop("case_ids")
        if identity["local_model"] is None:
            identity.pop("local_model")
        if identity["context"] == {"mode": "diff_only", "max_related_files": 3}:
            identity.pop("context")
        request_hash = fingerprint(dict(request=identity, retry_of=retry_of))
        replay = await asyncio.to_thread(self.store.replay, key, request_hash)
        if replay:
            return replay
        if self.worker.stopping:
            raise ServiceError(
                "SERVICE_STOPPING",
                "The service is stopping; start it before submitting an evaluation.",
                503,
            )
        dataset, digest = await asyncio.to_thread(load_dataset, payload.dataset_id)
        if payload.expected_sha256 is not None and payload.expected_sha256 != digest:
            raise ServiceError(
                "EVALUATION_DATASET_CHANGED",
                "The requested dataset hash does not match this installation.",
                409,
            )
        manifest = dataset_summary(dataset, digest, include_cases=True)
        available = {
            case["id"]
            for case in manifest["cases"]
            if payload.split == "all" or case["split"] == payload.split
        }
        if not set(payload.case_ids) <= available:
            raise ServiceError(
                "EVALUATION_CASES_INVALID",
                "Choose installed case IDs within the requested split.",
                422,
            )
        job = await asyncio.to_thread(
            self.store.create, options, manifest, key, request_hash, retry_of
        )
        self.worker.wakeup.set()
        return job

    async def cancel(self, identifier):
        job = await asyncio.to_thread(self.store.cancel, identifier)
        if (
            self.worker.current_kind == "evaluation"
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
                "Only failed, cancelled or interrupted evaluations can be retried.",
                409,
            )
        options = dict(previous["options"], expected_sha256=previous["dataset_sha256"])
        return await self.submit(EvaluationCreate.model_validate(options), key, identifier)


def evaluation_router(service, authenticate, authenticate_write):
    router = APIRouter(prefix="/api/v1", tags=["evaluations"])
    judgments = EvaluationJudgments(service.store)
    comparisons = EvaluationComparisonService(service.store)
    Key = Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=8, max_length=128, pattern="^[A-Za-z0-9_-]+$"),
    ]

    @router.get(
        "/evaluations/compare",
        response_model=EvaluationComparison,
        dependencies=[Depends(authenticate)],
    )
    async def compare_evaluations(baseline_id: UUID, candidate_id: UUID):
        return encoded_response(
            await asyncio.to_thread(comparisons.compare, str(baseline_id), str(candidate_id)),
            EvaluationComparison,
        )

    @router.get(
        "/evaluation-datasets", response_model=DatasetPage, dependencies=[Depends(authenticate)]
    )
    async def datasets(
        limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)
    ):
        def catalog():
            identifiers = sorted(DATASETS)
            return dict(
                items=[
                    dataset_summary(*load_dataset(identifier))
                    for identifier in identifiers[offset : offset + limit]
                ],
                total=len(identifiers),
                limit=limit,
                offset=offset,
            )

        return encoded_response(await asyncio.to_thread(catalog), DatasetPage)

    @router.get(
        "/evaluation-datasets/{dataset_id}",
        response_model=DatasetDetail,
        dependencies=[Depends(authenticate)],
    )
    async def dataset(dataset_id: Identifier):
        value, digest = await asyncio.to_thread(load_dataset, dataset_id)
        return encoded_response(dataset_summary(value, digest, include_cases=True), DatasetDetail)

    @router.post(
        "/evaluations",
        response_model=EvaluationJob,
        status_code=202,
        dependencies=[Depends(authenticate_write)],
    )
    async def submit(payload: EvaluationCreate, idempotency_key: Key = None):
        return encoded_response(await service.submit(payload, idempotency_key), EvaluationJob, 202)

    @router.get("/evaluations", response_model=EvaluationPage, dependencies=[Depends(authenticate)])
    async def listing(
        limit: int = Query(20, ge=1, le=50),
        offset: int = Query(0, ge=0, le=100000),
        dataset_id: Identifier | None = None,
        status: JobStatus | None = None,
        split: Split | None = None,
    ):
        return encoded_response(
            await asyncio.to_thread(service.store.list, limit, offset, dataset_id, status, split),
            EvaluationPage,
        )

    @router.get(
        "/evaluations/{evaluation_id}",
        response_model=EvaluationJob,
        dependencies=[Depends(authenticate)],
    )
    async def detail(evaluation_id: UUID):
        return encoded_response(
            await asyncio.to_thread(service.store.get, str(evaluation_id)), EvaluationJob
        )

    @router.get(
        "/evaluations/{evaluation_id}/cases/{case_id}/evidence",
        response_model=EvaluationEvidence,
        dependencies=[Depends(authenticate)],
    )
    async def evidence(evaluation_id: UUID, case_id: Identifier):
        return encoded_response(
            await asyncio.to_thread(judgments.evidence, str(evaluation_id), case_id),
            EvaluationEvidence,
        )

    @router.put(
        "/evaluations/{evaluation_id}/cases/{case_id}/judgment",
        response_model=EvaluationJob,
        dependencies=[Depends(authenticate_write)],
    )
    async def judge(evaluation_id: UUID, case_id: Identifier, payload: JudgmentCreate):
        return encoded_response(
            await asyncio.to_thread(
                judgments.save,
                str(evaluation_id),
                case_id,
                payload.expected_revision,
                payload.model_dump(mode="json")["decisions"],
            ),
            EvaluationJob,
        )

    @router.delete(
        "/evaluations/{evaluation_id}/cases/{case_id}/judgment",
        response_model=EvaluationJob,
        dependencies=[Depends(authenticate_write)],
    )
    async def clear_judgment(
        evaluation_id: UUID, case_id: Identifier, expected_revision: int = Query(ge=0)
    ):
        return encoded_response(
            await asyncio.to_thread(
                judgments.save, str(evaluation_id), case_id, expected_revision, None
            ),
            EvaluationJob,
        )

    @router.post(
        "/evaluations/{evaluation_id}/cancel",
        response_model=EvaluationJob,
        dependencies=[Depends(authenticate_write)],
    )
    async def cancel(evaluation_id: UUID):
        return encoded_response(await service.cancel(str(evaluation_id)), EvaluationJob)

    @router.post(
        "/evaluations/{evaluation_id}/retry",
        response_model=EvaluationJob,
        status_code=202,
        dependencies=[Depends(authenticate_write)],
    )
    async def retry(evaluation_id: UUID, idempotency_key: Key = None):
        return encoded_response(
            await service.retry(str(evaluation_id), idempotency_key), EvaluationJob, 202
        )

    @router.delete(
        "/evaluations/{evaluation_id}",
        response_model=EvaluationDeletion,
        dependencies=[Depends(authenticate_write)],
    )
    async def delete(evaluation_id: UUID):
        return await asyncio.to_thread(service.store.delete, str(evaluation_id))

    return router
