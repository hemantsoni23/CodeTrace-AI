import asyncio
import json
import re

import httpx2

from .errors import ServiceError
from .schemas import InstalledModel, ProviderReadiness, RuntimeProbe

MAX_RUNTIME_BYTES = 128 * 1024


class LocalRuntime:
    def __init__(self, origin: str):
        self.origin = RuntimeProbe(runtime_url=origin, local_only=True).runtime_url

    async def request(self, path: str, payload: dict | None = None) -> dict:
        try:
            async with httpx2.AsyncClient(
                trust_env=False,
                follow_redirects=False,
                timeout=5,
                headers={"Accept-Encoding": "identity"},
                limits=httpx2.Limits(max_connections=1),
            ) as client:
                async with client.stream(
                    "POST" if payload is not None else "GET",
                    self.origin + path,
                    json=payload,
                    timeout=120 if path == "/api/chat" else 5,
                ) as response:
                    if response.status_code != 200:
                        code = (
                            "MODEL_NOT_AVAILABLE"
                            if response.status_code == 404
                            else "MODEL_RUNTIME_ERROR"
                        )
                        raise ServiceError(
                            code,
                            "The local runtime rejected the request. Check its readiness and selected installed model.",
                            503,
                        )
                    if response.headers.get(
                        "content-encoding", "identity"
                    ) != "identity" or "application/json" not in response.headers.get(
                        "content-type", ""
                    ):
                        raise ValueError()
                    data = bytearray()
                    async for chunk in response.aiter_raw():
                        data.extend(chunk)
                        if len(data) > MAX_RUNTIME_BYTES:
                            raise ValueError()
                    value = json.loads(data)
                    if not isinstance(value, dict):
                        raise ValueError()
                    return value
        except httpx2.TimeoutException as error:
            raise ServiceError(
                "MODEL_TIMEOUT",
                "The local model request timed out. No provider fallback was used.",
                504,
            ) from error
        except httpx2.RequestError as error:
            raise ServiceError(
                "MODEL_RUNTIME_UNAVAILABLE",
                "Cannot reach the selected local runtime. Start it explicitly and inspect readiness.",
                503,
            ) from error
        except (ValueError, UnicodeError, RecursionError, MemoryError) as error:
            raise ServiceError(
                "MODEL_RUNTIME_INVALID",
                "The local runtime returned an invalid, encoded, or oversized response.",
                502,
            ) from error

    async def inspect(self, model: str | None = None) -> ProviderReadiness:
        async with asyncio.timeout(10):
            version = await self.request("/api/version")
            tags = await self.request("/api/tags")
            if (
                not isinstance(version.get("version"), str)
                or not 1 <= len(version["version"]) <= 64
            ):
                raise ServiceError(
                    "MODEL_RUNTIME_INVALID", "Runtime version is unavailable or invalid.", 502
                )
            rows = tags.get("models")
            if not isinstance(rows, list) or len(rows) > 200:
                raise ServiceError(
                    "MODEL_RUNTIME_INVALID",
                    "Installed model metadata is invalid or exceeds the supported limit.",
                    502,
                )
            models = []
            for row in rows:
                if not isinstance(row, dict):
                    raise ServiceError(
                        "MODEL_RUNTIME_INVALID", "Installed model metadata is invalid.", 502
                    )
                name, digest, size = row.get("name"), row.get("digest"), row.get("size")
                if (
                    not isinstance(name, str)
                    or len(name) > 128
                    or not isinstance(digest, str)
                    or not re.fullmatch(r"(sha256:)?[0-9a-f]{64}", digest)
                    or type(size) is not int
                    or size <= 0
                ):
                    continue
                if (
                    row.get("remote_host")
                    or row.get("remote_model")
                    or "cloud" in name.lower()
                    or not isinstance(row.get("details"), dict)
                    or row["details"].get("format") != "gguf"
                ):
                    continue
                models.append(InstalledModel(name=name, digest=digest, size_bytes=size))
            if model and any(item.name == model for item in models):
                info = await self.request("/api/show", {"model": model})
                if (
                    info.get("remote_host")
                    or info.get("remote_model")
                    or not isinstance(info.get("details"), dict)
                    or info["details"].get("format") != "gguf"
                ):
                    raise ServiceError(
                        "MODEL_NOT_LOCAL",
                        "Selected model metadata does not identify a local GGUF model.",
                        409,
                    )
                state = "ready"
            else:
                state = "model_missing" if model else "model_not_selected"
            return ProviderReadiness(
                state=state,
                runtime_url=self.origin,
                runtime_version=version["version"],
                selected_model=model,
                models=models,
            )
