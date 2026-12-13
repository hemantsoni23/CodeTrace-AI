import json
import os
from pathlib import Path

from ..errors import ServiceError
from ..files import open_private

MAX_REPORT_BYTES = 4 * 1024 * 1024


def encode_report(payload: dict) -> str:
    encoded = json.dumps(payload, indent=2, allow_nan=False) + "\n"
    if len(encoded.encode("utf-8")) > MAX_REPORT_BYTES:
        raise ServiceError("EVALUATION_REPORT_TOO_LARGE", "Evaluation report exceeds 4 MiB.")
    return encoded


def write_report(path: Path, encoded: str) -> None:
    descriptor = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
