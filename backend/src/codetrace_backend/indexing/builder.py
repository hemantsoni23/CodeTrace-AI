import hashlib
import json
from time import monotonic

from codetrace.errors import ReviewError

from ..errors import ServiceError
from ..jobs_store import fingerprint
from ..repositories import repository_error
from ..review_rules import checkpoint
from . import extractor
from .reader import input_file, manifest
from .schemas import IndexedFile, IndexResult

MAX_METADATA_BYTES = 8 * 1024 * 1024


class IndexBuilder:
    def __init__(self, store, repositories):
        self.store, self.repositories = store, repositories

    def build(self, job, cancel):
        limits = job["options"]["limits"]
        deadline = monotonic() + limits["timeout_seconds"]

        def check():
            checkpoint(cancel)
            if monotonic() >= deadline:
                raise ServiceError(
                    "INDEX_TIMEOUT",
                    "The bounded index deadline expired; the previous generation remains available.",
                    504,
                )

        record = self.repositories.database.get(job["repository_id"])
        record["exclusions"] = job["exclusions"]
        try:
            repository = self.repositories.open_repository(record, check)
            candidates, excluded = manifest(repository, job["options"]["untracked_paths"])
            selected = candidates[: limits["max_files"]]
            cached = self.store.cached(job["repository_id"])
            files, observed = [], []
            used = parsed = reused = metadata_bytes = 0
            for ordinal, (path, mode) in enumerate(selected):
                check()
                budget = min(limits["max_file_bytes"], limits["max_total_bytes"] - used)
                try:
                    source, signature, size = input_file(repository, path, mode, budget, check)
                except ReviewError as error:
                    if error.code not in {"INVALID_PATH", "UNSAFE_PATH"}:
                        raise
                    source, signature, size = None, ("unsafe_path",), 0
                observed.append((path, mode, budget, signature))
                digest = hashlib.sha256(source).hexdigest() if source is not None else None
                previous = cached.get(path)
                if source is None:
                    reason = (
                        "File exceeds the remaining byte budget or file-size limit."
                        if signature[0] == "over_budget"
                        else "File is missing, conflicted, non-regular, symbolic, or cannot be read safely."
                    )
                    value = dict(
                        path=path,
                        content_hash=None,
                        extractor_version=extractor.EXTRACTOR_VERSION,
                        status="skipped",
                        byte_count=size,
                        line_count=0,
                        symbols=[],
                        imports=[],
                        references=[],
                        symbols_count=0,
                        imports_count=0,
                        references_count=0,
                        limitations=[reason],
                    )
                else:
                    used += len(source)
                    if (
                        previous
                        and previous["content_hash"] == digest
                        and previous["extractor_version"] == extractor.EXTRACTOR_VERSION
                    ):
                        value = previous
                        reused += 1
                    else:
                        try:
                            if b"\0" in source:
                                raise UnicodeError()
                            text = source.decode("utf-8")
                        except UnicodeError:
                            value = dict(
                                path=path,
                                content_hash=digest,
                                extractor_version=extractor.EXTRACTOR_VERSION,
                                status="skipped",
                                byte_count=size,
                                line_count=0,
                                symbols=[],
                                imports=[],
                                references=[],
                                symbols_count=0,
                                imports_count=0,
                                references_count=0,
                                limitations=[
                                    "Only UTF-8 Python text without NUL bytes is indexed."
                                ],
                            )
                        else:
                            value = extractor.extract(text, path, digest, size, check)
                            parsed += 1
                value = IndexedFile.model_validate(value).model_dump(mode="json")
                metadata_bytes += len(json.dumps(value).encode())
                if metadata_bytes > MAX_METADATA_BYTES:
                    raise ServiceError(
                        "INDEX_LIMIT", "Index metadata exceeds 8 MiB; narrow file/byte limits.", 413
                    )
                files.append(value)
                self.store.progress(job["id"], ordinal + 1, len(selected))
            self.store.progress(job["id"], len(selected), len(selected), "validating")
            check()
            if manifest(repository, job["options"]["untracked_paths"]) != (candidates, excluded):
                raise ServiceError(
                    "INDEX_INPUTS_CHANGED",
                    "Index candidates changed during collection. Retry explicitly.",
                    409,
                )
            for path, mode, budget, signature in observed:
                check()
                try:
                    _, current, _ = input_file(repository, path, mode, budget, check)
                except ReviewError:
                    current = ("unsafe_path",)
                if current != signature:
                    raise ServiceError(
                        "INDEX_INPUTS_CHANGED",
                        "Saved inputs changed during indexing. Retry explicitly.",
                        409,
                    )
            self.repositories.open_repository(record, check)
            check()
        except ReviewError as error:
            raise repository_error(error) from error
        skipped = sum(value["status"] == "skipped" for value in files)
        errors = sum(value["status"] == "parse_error" for value in files)
        truncated = any(value["limitations"] for value in files)
        omitted = len(candidates) - len(selected)
        limitations = [
            "Privacy/generated exclusions and unsupported UTF-8 filenames are omitted; excluded_paths counts these Python paths.",
            "Historical saved-worktree metadata, not staged snapshots or a live freshness guarantee. Reviews do not require an index.",
            "Call names are syntactic candidates; imports, aliases, inheritance and dynamic behaviour are not resolved. No code was executed or source stored.",
        ]
        if omitted:
            limitations.append(
                f"File limit omitted {omitted} candidate(s); this generation covers only the selected prefix."
            )
        if skipped or errors or truncated:
            limitations.append(
                "Some files were skipped, failed parsing or had truncated metadata; inspect individual file limitations. Diff-only review remains available."
            )
        result = IndexResult(
            generation_id=job["id"],
            snapshot_hash=fingerprint(observed),
            extractor_version=extractor.EXTRACTOR_VERSION,
            files_considered=len(candidates),
            files_stored=len(files),
            files_parsed=parsed,
            files_reused=reused,
            files_removed=len(set(cached) - {value["path"] for value in files}),
            files_skipped=skipped,
            parse_errors=errors,
            files_omitted=omitted,
            excluded_paths=excluded,
            bytes_read=used,
            symbols=sum(value["symbols_count"] for value in files),
            imports=sum(value["imports_count"] for value in files),
            references=sum(value["references_count"] for value in files),
            partial=bool(omitted or skipped or errors or truncated),
            limitations=limitations,
        )
        return result.model_dump(mode="json"), files
