import argparse
import asyncio
import json
import sys
from pathlib import Path

from . import __version__
from .errors import ReviewError
from .models import MAX_MESSAGE_BYTES
from .repository import Repository
from .service import EngineService


def emit(message: dict) -> None:
    line = json.dumps(message, ensure_ascii=True, separators=(",", ":"))
    if len(line.encode()) > MAX_MESSAGE_BYTES:
        line = json.dumps({"type": "response", "id": message.get("id"), "error": {
            "code": "LIMIT_EXCEEDED", "message": "Engine response exceeds the protocol limit."}})
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


async def serve(root: Path, exclusions: list[str]) -> None:
    repository = await asyncio.to_thread(Repository, root, exclusions)
    service = EngineService(repository)
    emit({"type": "ready", "protocol_version": 1, "engine_version": __version__})
    seen: set[str] = set()
    while True:
        line = await asyncio.to_thread(sys.stdin.buffer.readline, MAX_MESSAGE_BYTES + 1)
        if not line:
            break
        request_id = None
        try:
            if len(line) > MAX_MESSAGE_BYTES:
                emit({"type": "response", "id": None, "error": {
                    "code": "LIMIT_EXCEEDED", "message": "Request exceeds the protocol line limit."}})
                break
            try:
                request = json.loads(line)
            except (ValueError, UnicodeError, RecursionError) as exc:
                raise ReviewError("INVALID_REQUEST", "Expected one JSON request per line.") from exc
            if not isinstance(request, dict):
                raise ReviewError("INVALID_REQUEST", "Request must be an object.")
            candidate = request.get("id")
            if not isinstance(candidate, str) or not candidate or len(candidate) > 128:
                raise ReviewError("INVALID_REQUEST", "A string request ID is required.")
            request_id = candidate
            if request_id in seen:
                raise ReviewError("DUPLICATE_ID", "Request IDs cannot be reused during an engine session.")
            if len(seen) >= 10000:
                raise ReviewError("SESSION_LIMIT", "Restart the engine after 10,000 requests.")
            seen.add(request_id)
            method, params = request.get("method"), request.get("params", {})
            if request.get("type") != "request" or not isinstance(method, str) or not isinstance(params, dict):
                raise ReviewError("INVALID_REQUEST", "Expected request type, method and object params.")
            if method == "engine.shutdown":
                emit({"type": "response", "id": request_id, "result": {"stopped": True}})
                break
            result = await service.dispatch(method, params)
            emit({"type": "response", "id": request_id, "result": result})
        except ReviewError as exc:
            emit({"type": "response", "id": request_id, "error": exc.to_dict()})
        except (OSError, ValueError, TypeError) as exc:
            print(f"Engine request failed: {type(exc).__name__}", file=sys.stderr)
            emit({"type": "response", "id": request_id, "error": {
                "code": "ENGINE_ERROR", "message": "The engine could not complete this request. Check workspace permissions."}})


def main() -> None:
    parser = argparse.ArgumentParser(description="CodeTrace local change inspection engine")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--exclude", action="append", default=[])
    args = parser.parse_args()
    try:
        asyncio.run(serve(args.workspace, args.exclude))
    except (ReviewError, OSError) as exc:
        error = exc.to_dict() if isinstance(exc, ReviewError) else {
            "code": "STARTUP_FAILED", "message": "Could not open the selected workspace."}
        emit({"type": "event", "event": "engine.error", "params": error})
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
