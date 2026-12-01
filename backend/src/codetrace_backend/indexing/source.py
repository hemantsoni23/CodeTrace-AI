import hashlib

from codetrace.errors import ReviewError

from ..errors import ServiceError
from ..repositories import repository_error
from .reader import input_file, manifest

MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_EXCERPT_BYTES = 32768


class IndexedSourceReader:
    def __init__(self, store, repositories):
        self.store, self.repositories = store, repositories

    def read(
        self,
        repository_id,
        generation_id,
        path,
        content_hash,
        line_start=1,
        line_end=80,
        check=lambda: None,
    ):
        metadata = self.store.detail(repository_id, path)
        if metadata["generation_id"] != generation_id or metadata["content_hash"] != content_hash:
            raise ServiceError(
                "INDEX_CHANGED",
                "Index generation or file metadata changed. Search or refresh again.",
                409,
            )
        if metadata["status"] == "skipped" or metadata["byte_count"] > MAX_SOURCE_BYTES:
            raise ServiceError(
                "SOURCE_UNAVAILABLE",
                "Indexed source was skipped or exceeds the source-read bound.",
                409,
            )
        text = self.current_text(repository_id, path, content_hash, check, allow_untracked=True)
        lines = text.splitlines()
        if line_start > len(lines) or line_end < line_start:
            raise ServiceError(
                "SOURCE_RANGE_INVALID",
                "The requested range is outside the current indexed source.",
                422,
            )
        selected, used = [], 0
        stop = min(line_end, len(lines), line_start + 199)
        for line in range(line_start, stop + 1):
            check()
            value = lines[line - 1]
            size = len(value.encode())
            if used + size > MAX_EXCERPT_BYTES:
                break
            selected.append(dict(line=line, text=value))
            used += size
        if not selected:
            raise ServiceError(
                "SOURCE_EXCERPT_TOO_LARGE",
                "The first requested line exceeds the 32 KiB excerpt budget. Select another range.",
                413,
            )
        self.assert_generation(repository_id, generation_id)
        return dict(
            repository_id=repository_id,
            generation_id=generation_id,
            path=path,
            content_hash=content_hash,
            line_start=line_start,
            line_end=selected[-1]["line"] if selected else line_start - 1,
            lines=selected,
            truncated=not selected or selected[-1]["line"] < min(line_end, len(lines)),
        )

    def assert_generation(self, repository_id, generation_id):
        current = self.store.status(repository_id)["result"]
        if not current or current["generation_id"] != generation_id:
            raise ServiceError(
                "INDEX_CHANGED", "Index generation changed while reading. Search again.", 409
            )

    def current_text(
        self,
        repository_id,
        path,
        content_hash,
        check,
        *,
        allow_untracked=False,
        max_bytes=MAX_SOURCE_BYTES,
    ):
        record = self.repositories.database.get(repository_id)
        try:
            repository = self.repositories.open_repository(record, check)
            tracked, _ = manifest(repository, [])
            modes = dict(tracked)
            if path not in modes and allow_untracked:
                tracked, _ = manifest(repository, [path])
                modes = dict(tracked)
            if path not in modes:
                raise ServiceError(
                    "SOURCE_UNAVAILABLE",
                    "File is no longer included by the current tracked-file policy.",
                    409,
                )
            data, _, _ = input_file(
                repository, path, modes[path], min(max_bytes, MAX_SOURCE_BYTES), check
            )
            if data is None or hashlib.sha256(data).hexdigest() != content_hash:
                raise ServiceError(
                    "SOURCE_CHANGED",
                    "Saved source no longer matches the indexed hash. Refresh the index.",
                    409,
                )
            if b"\0" in data:
                raise ServiceError("SOURCE_UNAVAILABLE", "Source is not supported UTF-8 text.", 409)
            text = data.decode("utf-8")
            self.repositories.open_repository(record, check)
            return text
        except ReviewError as error:
            raise repository_error(error) from error
        except UnicodeError as error:
            raise ServiceError(
                "SOURCE_UNAVAILABLE", "Source is not supported UTF-8 text.", 409
            ) from error
