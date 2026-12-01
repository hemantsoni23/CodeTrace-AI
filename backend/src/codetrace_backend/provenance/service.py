import asyncio
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from ..errors import ServiceError
from ..reviews import encoded_response
from ..schemas import SnapshotHash
from .codex import (
    AdapterCapabilities,
    CodexHookInspection,
    CodexHookInspectionCreate,
    capabilities,
    inspect_hook,
)
from .mapping import content_hash, resolve_ranges
from .schemas import LabelCreate, LabelDeletion, LabelPage, PathName, ProvenanceReport, SourceLabel
from .store import CAPACITY, ProvenanceStore

LIMITATIONS = [
    "Labels are explicit self-reports about selected changed after-side lines, not independent authorship evidence. Unknown does not mean human or AI.",
    "Labels match only this exact scope fingerprint and file content. Subsequent edits, moves, undo and different untracked selections are not remapped.",
    "No real agent adapter is supported or enabled. Fixture events never establish recorded AI; agent and model identities are independent optional fields.",
    "No authorship percentages are calculated. Review provider/model identity does not identify the source of code.",
]


class ProvenanceService:
    def __init__(self, database, repositories):
        self.store, self.repositories = ProvenanceStore(database), repositories

    async def label(self, payload):
        snapshot = await self.repositories.snapshot(
            str(payload.repository_id), payload.scope, payload.paths, payload.snapshot_hash
        )
        file = next((file for file in snapshot["files"] if file["path"] == payload.path), None)
        if not file or file["skip_reason"] or not file["added_lines"]:
            raise ServiceError(
                "LABEL_TARGET_INVALID",
                "Choose a collected Python change with added after-side lines.",
                400,
            )
        if payload.range:
            selected = payload.range
            added = set(file["added_lines"])
            if selected.end - selected.start >= 1000 or not all(
                line in added for line in range(selected.start, selected.end + 1)
            ):
                raise ServiceError(
                    "LABEL_RANGE_INVALID",
                    "Select at most 1000 contiguous changed after-side lines.",
                    400,
                )
        return await asyncio.to_thread(self.store.create, payload, content_hash(file["after"]))

    def resolve(self, snapshot, paths):
        repository_id, digest, scope = (
            snapshot["repository_id"],
            snapshot["snapshot_hash"],
            snapshot["scope"],
        )
        labels = self.store.labels(repository_id, CAPACITY, 0, digest)["items"]
        events = self.store.events(repository_id, digest)
        files = []
        for file in snapshot["files"]:
            labelable = not file["skip_reason"] and bool(file["added_lines"])
            file_hash = content_hash(file["after"]) if not file["skip_reason"] else None
            matching = [
                label
                for label in labels
                if label["scope"] == scope
                and label["path"] == file["path"]
                and label["content_hash"] == file_hash
            ]
            ranges, attribution, status, notes = resolve_ranges(
                file["added_lines"] if labelable else [], matching
            )
            file_events = [
                event
                for event in events
                if event["scope"] == scope and event["event"]["relative_path"] == file["path"]
            ]
            if file["skip_reason"]:
                notes.append(file["skip_reason"])
            elif not labelable:
                notes.append("No added after-side lines; deletion-only attribution is unsupported.")
            if notes:
                labelable = False
            if file_events:
                notes.append(
                    "Fixture mapping is available for inspection; it cannot establish recorded authorship."
                )
            files.append(
                dict(
                    path=file["path"],
                    content_hash=file_hash,
                    source_attribution=attribution,
                    status=status,
                    labelable=bool(labelable),
                    ranges=ranges,
                    labels=matching,
                    events=file_events,
                    limitations=notes,
                )
            )
        return dict(
            repository_id=repository_id,
            scope=scope,
            paths=sorted(paths),
            snapshot_hash=digest,
            captured_at=snapshot["captured_at"],
            files=files,
            limitations=[*snapshot["limitations"], *LIMITATIONS],
        )


def provenance_router(service, authenticate, authenticate_write):
    router = APIRouter(prefix="/api/v1", tags=["provenance"])

    @router.get(
        "/provenance/adapters",
        response_model=AdapterCapabilities,
        dependencies=[Depends(authenticate)],
    )
    async def adapter_capabilities():
        return capabilities()

    @router.post(
        "/repositories/{repository_id}/provenance/codex/inspect",
        response_model=CodexHookInspection,
        dependencies=[Depends(authenticate_write)],
    )
    async def inspect_codex_hook(repository_id: UUID, payload: CodexHookInspectionCreate):
        record = await asyncio.to_thread(service.store.database.get, str(repository_id))
        await asyncio.to_thread(service.repositories.check_root, record)
        if payload.event.cwd != record["root"]:
            raise ServiceError(
                "HOOK_WORKSPACE_MISMATCH",
                "The example cwd must equal the registered canonical root.",
                409,
            )
        return inspect_hook(str(repository_id), payload.event)

    @router.get(
        "/repositories/{repository_id}/provenance",
        response_model=ProvenanceReport,
        dependencies=[Depends(authenticate)],
    )
    async def inspect_provenance(
        repository_id: UUID,
        scope: Literal["staged", "unstaged", "untracked"] = "unstaged",
        path: Annotated[list[PathName], Query(max_length=20)] = [],
        snapshot_hash: SnapshotHash | None = None,
    ):
        snapshot = await service.repositories.snapshot(
            str(repository_id), scope, path, snapshot_hash
        )
        return encoded_response(
            await asyncio.to_thread(service.resolve, snapshot, path), ProvenanceReport
        )

    @router.post(
        "/provenance/labels",
        response_model=SourceLabel,
        status_code=201,
        dependencies=[Depends(authenticate_write)],
    )
    async def label_source(payload: LabelCreate):
        return await service.label(payload)

    @router.get(
        "/repositories/{repository_id}/provenance/labels",
        response_model=LabelPage,
        dependencies=[Depends(authenticate)],
    )
    async def list_labels(
        repository_id: UUID,
        snapshot_hash: SnapshotHash | None = None,
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0, le=100000),
    ):
        return encoded_response(
            await asyncio.to_thread(
                service.store.labels, str(repository_id), limit, offset, snapshot_hash
            ),
            LabelPage,
        )

    @router.delete(
        "/provenance/labels/{label_id}",
        response_model=LabelDeletion,
        dependencies=[Depends(authenticate_write)],
    )
    async def delete_label(label_id: UUID):
        return await asyncio.to_thread(service.store.remove, str(label_id))

    return router
