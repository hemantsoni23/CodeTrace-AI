import asyncio

from . import __version__
from .errors import ReviewError
from .repository import Repository


class EngineService:
    def __init__(self, repository: Repository):
        self.repository = repository

    async def dispatch(self, method: str, params: dict) -> object:
        if method == "engine.health":
            return {"protocol_version": 1, "engine_version": __version__}
        if method == "workspace.inspect":
            return await asyncio.to_thread(self.repository.inspect)
        if method == "changes.list":
            scope = params.get("scope")
            if not isinstance(scope, str) or scope not in {"staged", "unstaged", "untracked"}:
                raise ReviewError("INVALID_PARAMS", "Choose staged, unstaged, or untracked scope.")
            paths = params.get("paths", [])
            if not isinstance(paths, list) or len(paths) > 20 or any(
                not isinstance(path, str) or not path or len(path) > 4096 for path in paths
            ):
                raise ReviewError("INVALID_PARAMS", "paths must contain at most 20 relative paths.")
            if scope != "untracked" and paths:
                raise ReviewError("INVALID_PARAMS", "Path selection is supported only for untracked scope.")
            snapshot = await asyncio.to_thread(self.repository.collect, scope, paths)
            result = snapshot.to_dict()
            result["untracked"] = await asyncio.to_thread(self.repository.untracked)
            return result
        raise ReviewError("METHOD_NOT_FOUND", "Unknown engine method.")
