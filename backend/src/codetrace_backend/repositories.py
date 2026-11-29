import asyncio
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from codetrace.errors import ReviewError
from codetrace.models import CollectionLimits
from codetrace.repository import Repository
from fastapi import APIRouter, Depends, Query, Response
from pydantic import StringConstraints

from .errors import ServiceError
from .schemas import (
    ActiveRepository,
    ChangesResponse,
    DiffResponse,
    RepositoryCreate,
    RepositoryDetail,
    RepositoryPage,
    RepositorySelection,
)
from .storage import Database, now

MAX_RESPONSE_BYTES = 4 * 1024 * 1024
RelativePath = Annotated[str, StringConstraints(min_length=1, max_length=4096)]


def path_identity(path: Path) -> tuple[int, int]:
    info = path.stat()
    return info.st_dev, info.st_ino


def git_identity(repository: Repository) -> tuple[str, int, int]:
    path = Path(
        os.fsdecode(repository.git("rev-parse", "--absolute-git-dir")).removesuffix("\n")
    ).resolve(strict=True)
    return str(path), *path_identity(path)


def repository_error(error: ReviewError) -> ServiceError:
    status = (
        503
        if error.code in {"GIT_UNAVAILABLE", "GIT_TIMEOUT", "GIT_ERROR"}
        else 409
        if error.code == "SNAPSHOT_CHANGED"
        else 413
        if error.code == "LIMIT_EXCEEDED"
        else 400
    )
    return ServiceError(error.code, error.message, status)


def safe_display(path: str) -> str:
    return path.encode("utf-8", errors="backslashreplace").decode("utf-8")


class RepositoryService:
    def __init__(self, database: Database):
        self.database = database
        self._inspection = asyncio.Lock()

    @staticmethod
    def registration(payload: RepositoryCreate) -> dict:
        root = Path(payload.root)
        if not root.is_absolute() or ".." in root.parts:
            raise ServiceError(
                "INVALID_ROOT", "Choose an absolute repository root without parent traversal."
            )
        if root.is_symlink() or (root / ".git").is_symlink():
            raise ServiceError(
                "UNSAFE_ROOT", "Repository roots and Git metadata must not be symbolic links."
            )
        try:
            repository = Repository(
                root, payload.exclusions, CollectionLimits(**payload.limits.model_dump())
            )
            root_device, root_inode = path_identity(repository.root)
            git_dir, git_device, git_inode = git_identity(repository)
            return {
                "root": str(repository.root),
                "name": payload.name or repository.root.name or "Repository",
                "root_device": root_device,
                "root_inode": root_inode,
                "git_dir": git_dir,
                "git_device": git_device,
                "git_inode": git_inode,
                "exclusions": payload.exclusions,
                "limits": payload.limits.model_dump(),
            }
        except ReviewError as exc:
            raise repository_error(exc) from exc
        except OSError as exc:
            raise ServiceError(
                "REPOSITORY_UNAVAILABLE", "The selected repository root is unavailable.", 409
            ) from exc

    @staticmethod
    def check_root(record: dict) -> Path:
        root = Path(record["root"])
        try:
            if (
                root.is_symlink()
                or root.resolve(strict=True) != root
                or (root / ".git").is_symlink()
            ):
                raise ServiceError(
                    "REPOSITORY_IDENTITY_CHANGED",
                    "The registered root changed. Remove and register it again to trust the new location.",
                    409,
                )
            if path_identity(root) != (record["root_device"], record["root_inode"]):
                raise ServiceError(
                    "REPOSITORY_IDENTITY_CHANGED",
                    "The registered directory was replaced. Remove and register it again.",
                    409,
                )
            git_dir = Path(record["git_dir"])
            if git_dir.resolve(strict=True) != git_dir or path_identity(git_dir) != (
                record["git_device"],
                record["git_inode"],
            ):
                raise ServiceError(
                    "REPOSITORY_IDENTITY_CHANGED",
                    "The registered Git metadata changed. Register the repository again.",
                    409,
                )
            return root
        except OSError as exc:
            raise ServiceError(
                "REPOSITORY_UNAVAILABLE",
                "The registered repository is unavailable. Restore it or remove its registration.",
                409,
            ) from exc

    @classmethod
    def open_repository(
        cls, record: dict, check_cancel: Callable[[], None] | None = None
    ) -> Repository:
        root = cls.check_root(record)
        repository = Repository(
            root, record["exclusions"], CollectionLimits(**record["limits"]), check_cancel
        )
        if git_identity(repository) != (
            record["git_dir"],
            record["git_device"],
            record["git_inode"],
        ):
            raise ServiceError(
                "REPOSITORY_IDENTITY_CHANGED",
                "The repository now points to different Git metadata. Register it again.",
                409,
            )
        return repository

    @classmethod
    def detail_sync(cls, record: dict) -> dict:
        try:
            repository = cls.open_repository(record)
            branch = repository.inspect()["branch"]
            head = repository.head()
            return {**record, "branch": branch, "head": head}
        except ReviewError as exc:
            raise repository_error(exc) from exc

    async def register(self, payload: RepositoryCreate) -> dict:
        record = await asyncio.to_thread(self.registration, payload)
        stored = await asyncio.to_thread(self.database.register, record, payload.make_active)
        return await asyncio.to_thread(self.detail_sync, stored)

    async def detail(self, identifier: str) -> dict:
        record = await asyncio.to_thread(self.database.get, identifier)
        return await asyncio.to_thread(self.detail_sync, record)

    async def select(self, identifier: str | None) -> dict:
        if identifier:
            await self.detail(identifier)
        return {"repository": await asyncio.to_thread(self.database.set_active, identifier)}

    def snapshot_sync(
        self,
        identifier: str,
        scope: str,
        paths: list[str],
        expected_hash: str | None,
        check_cancel: Callable[[], None] | None = None,
    ) -> dict:
        record = self.database.get(identifier)
        try:
            repository = self.open_repository(record, check_cancel)
            snapshot = repository.collect(scope, paths)
            self.check_root(record)
            if expected_hash and expected_hash != snapshot.snapshot_hash:
                raise ServiceError(
                    "SNAPSHOT_CHANGED",
                    "The saved scope changed. Refresh changes before requesting this diff.",
                    409,
                )
            files = []
            limitations = list(snapshot.limitations)
            for change in snapshot.changes:
                value = change.to_dict()
                if any(
                    value[key] is not None and safe_display(value[key]) != value[key]
                    for key in ("path", "old_path")
                ):
                    value.update(
                        path=safe_display(value["path"]),
                        old_path=safe_display(value["old_path"]) if value["old_path"] else None,
                        skip_reason="Non-UTF-8 filenames are unsupported.",
                        before="",
                        after="",
                        diff="",
                        added_lines=[],
                        removed_lines=[],
                        hunks=[],
                    )
                    limitations.append("A non-UTF-8 filename was skipped.")
                value.update(
                    additions=len(value["added_lines"]), deletions=len(value["removed_lines"])
                )
                files.append(value)
            untracked = repository.untracked()
            self.open_repository(record, check_cancel)
            if len(untracked) == 1000:
                limitations.append("Untracked candidates are limited to the first 1,000 paths.")
            return {
                "repository_id": identifier,
                "scope": scope,
                "base_ref": snapshot.base_ref,
                "snapshot_hash": snapshot.snapshot_hash,
                "captured_at": now(),
                "limits": record["limits"],
                "limitations": list(dict.fromkeys(limitations)),
                "untracked": [safe_display(path) for path in untracked],
                "files": files,
            }
        except ReviewError as exc:
            raise repository_error(exc) from exc

    async def snapshot(
        self,
        identifier: str,
        scope: str,
        paths: list[str],
        expected_hash: str | None,
        check_cancel: Callable[[], None] | None = None,
    ) -> dict:
        if (scope == "untracked" and not paths) or (scope != "untracked" and paths):
            raise ServiceError(
                "INVALID_SELECTION",
                "Only untracked scope accepts explicit path selections, and requires at least one.",
            )
        try:
            await asyncio.wait_for(self._inspection.acquire(), timeout=1)
        except TimeoutError as exc:
            raise ServiceError(
                "BUSY", "A repository inspection is active. Retry after it completes.", 409
            ) from exc
        try:
            worker = asyncio.create_task(
                asyncio.to_thread(
                    self.snapshot_sync, identifier, scope, paths, expected_hash, check_cancel
                )
            )
        except BaseException:
            self._inspection.release()
            raise

        def finished(task):
            self._inspection.release()
            if not task.cancelled():
                task.exception()

        worker.add_done_callback(finished)
        return await asyncio.shield(worker)


def snapshot_response(payload: dict, *, include_source: bool) -> Response:
    model = DiffResponse if include_source else ChangesResponse
    result = model.model_validate(payload)
    encoded = json.dumps(
        result.model_dump(mode="json"), ensure_ascii=True, separators=(",", ":")
    ).encode()
    if len(encoded) > MAX_RESPONSE_BYTES:
        raise ServiceError(
            "RESPONSE_TOO_LARGE",
            "The encoded snapshot exceeds 4 MiB. Reduce repository collection limits.",
            413,
        )
    return Response(encoded, media_type="application/json")


def repository_router(service: RepositoryService, authenticate, authenticate_write) -> APIRouter:
    router = APIRouter(prefix="/api/v1/repositories", tags=["repositories"])

    @router.get("", response_model=RepositoryPage, dependencies=[Depends(authenticate)])
    async def list_repositories(
        limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)
    ):
        return await asyncio.to_thread(service.database.list, limit, offset)

    @router.post(
        "",
        response_model=RepositoryDetail,
        status_code=201,
        dependencies=[Depends(authenticate_write)],
    )
    async def register_repository(payload: RepositoryCreate):
        return await service.register(payload)

    @router.get("/active", response_model=ActiveRepository, dependencies=[Depends(authenticate)])
    async def active_repository():
        return {"repository": await asyncio.to_thread(service.database.active)}

    @router.put(
        "/active", response_model=ActiveRepository, dependencies=[Depends(authenticate_write)]
    )
    async def select_repository(payload: RepositorySelection):
        return await service.select(str(payload.repository_id) if payload.repository_id else None)

    @router.get(
        "/{repository_id}", response_model=RepositoryDetail, dependencies=[Depends(authenticate)]
    )
    async def repository_detail(repository_id: UUID):
        return await service.detail(str(repository_id))

    @router.delete("/{repository_id}", status_code=204, dependencies=[Depends(authenticate_write)])
    async def remove_repository(repository_id: UUID):
        await asyncio.to_thread(service.database.delete, str(repository_id))
        return Response(status_code=204)

    @router.get(
        "/{repository_id}/changes",
        response_model=ChangesResponse,
        dependencies=[Depends(authenticate)],
    )
    async def changes(
        repository_id: UUID,
        scope: Literal["staged", "unstaged", "untracked"] = "unstaged",
        paths: Annotated[list[RelativePath] | None, Query(alias="path", max_length=20)] = None,
    ):
        return snapshot_response(
            await service.snapshot(str(repository_id), scope, paths or [], None),
            include_source=False,
        )

    @router.get(
        "/{repository_id}/diff", response_model=DiffResponse, dependencies=[Depends(authenticate)]
    )
    async def diff(
        repository_id: UUID,
        scope: Literal["staged", "unstaged", "untracked"] = "unstaged",
        paths: Annotated[list[RelativePath] | None, Query(alias="path", max_length=20)] = None,
        snapshot_hash: Annotated[str | None, Query(pattern="^[0-9a-f]{64}$")] = None,
    ):
        return snapshot_response(
            await service.snapshot(str(repository_id), scope, paths or [], snapshot_hash),
            include_source=True,
        )

    return router
