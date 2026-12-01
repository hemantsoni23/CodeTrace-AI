import hashlib
from time import monotonic

from .context_models import ContextOptions, ContextSelection
from .errors import ServiceError
from .indexing import extractor
from .indexing.search import IndexSearch
from .indexing.source import IndexedSourceReader
from .model_context import collect_context, encode_context
from .review_rules import checkpoint

MAX_CONTEXT_ITEMS = 40
MAX_CANDIDATE_PROBES = 10
MAX_RELATED_READ_BYTES = 8 * 1024 * 1024


class ReviewContext:
    def __init__(self, store, repositories):
        self.store, self.repositories = store, repositories
        self.search = IndexSearch(store)
        self.source = IndexedSourceReader(store, repositories)

    def prepare(self, repository_id, snapshot, options: ContextOptions, budget, cancel):
        deadline = monotonic() + 15

        def check():
            checkpoint(cancel)
            if monotonic() >= deadline:
                raise ServiceError(
                    "CONTEXT_TIMEOUT", "Context collection exceeded its cooperative deadline.", 504
                )

        expanded = options.mode != "diff_only"
        context, skipped, limitations = collect_context(
            snapshot, max(512, budget * 3 // 5) if expanded else budget, cancel
        )
        items, omitted, query_names = [], [], []
        generation = None
        if expanded and context["files"]:
            limitations = [
                value
                for value in limitations
                if not value.startswith("Diff-only local-model review")
            ]
            limitations.append(
                "Expanded context reserves part of the same byte budget for enclosing definitions/imports and optional related candidates. Findings remain restricted to supplied changed after-side lines."
            )
            originals = {file["path"]: file for file in snapshot["files"]}
            for entry in context["files"]:
                check()
                file = originals[entry["path"]]
                digest = hashlib.sha256(file["after"].encode()).hexdigest()
                metadata = extractor.extract(
                    file["after"], file["path"], digest, len(file["after"].encode()), check
                )
                if metadata["status"] != "indexed":
                    omitted.append(
                        dict(
                            path=file["path"],
                            reason="AST parsing unavailable; supplied diff context retained.",
                        )
                    )
                    continue
                if metadata["limitations"]:
                    limitations.extend(metadata["limitations"])
                query_names.extend(
                    reference["name"].split(".")[-1] for reference in metadata["references"]
                )
                for imported in metadata["imports"]:
                    query_names.extend(
                        value
                        for value in (imported["name"], imported["module"].split(".")[-1])
                        if value and value.isidentifier()
                    )
                query_names.extend(term["term"] for term in metadata.get("terms", [])[:8])
                added = set(file["added_lines"])
                symbols = [
                    symbol
                    for symbol in metadata["symbols"]
                    if any(symbol["line_start"] <= line <= symbol["line_end"] for line in added)
                ]
                symbols.sort(
                    key=lambda value: (
                        value["line_end"] - value["line_start"],
                        value["line_start"],
                        value["qualified_name"],
                    )
                )
                scopes = [
                    (
                        symbol["line_start"],
                        symbol["line_end"],
                        "enclosing_definition",
                        f"Encloses changed lines: {symbol['qualified_name']}.",
                    )
                    for symbol in symbols[:2]
                ]
                scopes.extend(
                    (
                        value["line_start"],
                        value["line_end"],
                        "imports",
                        "Import from the selected file; no dependency resolution asserted.",
                    )
                    for value in metadata["imports"][:2]
                )
                lines = file["after"].splitlines()
                for start, end, role, reason in scopes:
                    check()
                    if len(items) >= MAX_CONTEXT_ITEMS - 5:
                        limitations.append("Context item count was truncated.")
                        break
                    previous = set(value["line"] for value in entry["after"])
                    provided = set(previous)
                    for line in range(start, min(end, start + 199) + 1):
                        check()
                        if line in provided:
                            continue
                        entry["after"].append(dict(line=line, text=lines[line - 1]))
                        if line in added:
                            entry["added_lines"].append(line)
                        if len(encode_context(context).encode()) > budget:
                            entry["after"].pop()
                            if line in added:
                                entry["added_lines"].pop()
                            break
                        provided.add(line)
                    if not any(start <= line <= end for line in provided):
                        omitted.append(
                            dict(
                                path=file["path"],
                                reason="Enclosing/import context did not fit the byte budget.",
                            )
                        )
                        continue
                    entry["after"].sort(key=lambda value: value["line"])
                    entry["added_lines"].sort()
                    items.append(
                        dict(
                            path=file["path"],
                            content_hash=digest,
                            source_scope=snapshot["scope"],
                            role=role,
                            line_start=start,
                            line_end=end,
                            reasons=[reason],
                            truncated=not all(line in provided for line in range(start, end + 1)),
                        )
                    )
            if options.mode == "related" and query_names:
                context["related"] = []
                if len(encode_context(context).encode()) > budget:
                    context.pop("related")
                    limitations.append("Related-context envelope did not fit the byte budget.")
                else:
                    generation = self._related(
                        repository_id,
                        context,
                        items,
                        omitted,
                        limitations,
                        query_names,
                        options.max_related_files,
                        budget,
                        check,
                        set(originals),
                    )
            elif options.mode == "related":
                limitations.append(
                    "No supported AST identifiers were available for related retrieval; diff/AST context retained."
                )
        if any(item["truncated"] for item in items):
            limitations.append(
                "Some enclosing or related ranges were truncated; inspect the actual supplied numbered lines in preview."
            )
        related = sum(item["role"] == "related_candidate" for item in items)
        effective = "related" if related else "diff_ast" if items else "diff_only"
        if options.mode != effective:
            limitations.append(
                f"Requested {options.mode}; effective context is {effective} because no further supported context fit or passed validation."
            )
        report = ContextSelection(
            requested=options.mode,
            effective=effective,
            input_bytes=len(encode_context(context).encode()),
            related_files=related,
            generation_id=generation,
            items=items,
            skipped=omitted,
            limitations=list(dict.fromkeys(limitations)),
        )
        return context, skipped, report.limitations, report.model_dump(mode="json")

    def _related(
        self,
        repository_id,
        context,
        items,
        omitted,
        limitations,
        names,
        maximum,
        budget,
        check,
        changed,
    ):
        current = self.store.status(repository_id)["result"]
        if not current:
            limitations.append(
                "No index generation is available; refresh the index to enable related candidates."
            )
            return None
        generation = current["generation_id"]
        candidates = {}
        for name in list(dict.fromkeys(names))[:8]:
            check()
            page = self.search.search(repository_id, name, limit=50)
            if page["generation_id"] != generation:
                limitations.append("Index changed while ranking; related context omitted.")
                return generation
            for hit in page["items"]:
                if hit["path"] in changed or not hit["content_hash"]:
                    continue
                candidate = candidates.setdefault(
                    hit["path"],
                    dict(
                        path=hit["path"],
                        content_hash=hit["content_hash"],
                        score=0,
                        reasons=[],
                        anchor=None,
                    ),
                )
                candidate["score"] += hit["score"]
                candidate["reasons"].extend(hit["reasons"])
                if hit["kind"] == "symbol" and candidate["anchor"] is None:
                    candidate["anchor"] = (hit["line_start"], hit["line_end"])
        read_bytes = 0
        for candidate in sorted(
            candidates.values(), key=lambda value: (-value["score"], value["path"])
        )[:MAX_CANDIDATE_PROBES]:
            check()
            if len(context["related"]) >= maximum:
                limitations.append("Related candidates were limited by the selected file count.")
                break
            path = candidate["path"]
            try:
                metadata = self.store.detail(repository_id, path)
                if metadata["generation_id"] != generation or metadata["status"] != "indexed":
                    raise ServiceError(
                        "INDEX_CHANGED", "Candidate metadata unavailable or changed.", 409
                    )
                charge = min(metadata["byte_count"], 2 * 1024 * 1024)
                if not charge or charge > MAX_RELATED_READ_BYTES - read_bytes:
                    omitted.append(dict(path=path, reason="Related source-read budget exceeded."))
                    continue
                read_bytes += charge
                text = self.source.current_text(
                    repository_id, path, candidate["content_hash"], check, max_bytes=charge
                )
                lines = text.splitlines()
                start, end = candidate["anchor"] or (1, min(len(lines), 80))
                if start > len(lines):
                    raise ServiceError(
                        "SOURCE_CHANGED", "Candidate range no longer available.", 409
                    )
                reasons = list(dict.fromkeys(candidate["reasons"]))[:3]
                entry = dict(
                    path=path,
                    content_hash=candidate["content_hash"],
                    source_scope="saved_worktree",
                    reasons=reasons,
                    lines=[],
                )
                context["related"].append(entry)
                for line in range(start, min(end, start + 119) + 1):
                    check()
                    entry["lines"].append(dict(line=line, text=lines[line - 1]))
                    if len(encode_context(context).encode()) > budget:
                        entry["lines"].pop()
                        break
                if not entry["lines"]:
                    context["related"].pop()
                    omitted.append(
                        dict(
                            path=path, reason="Related excerpt did not fit the shared byte budget."
                        )
                    )
                    continue
                items.append(
                    dict(
                        path=path,
                        content_hash=candidate["content_hash"],
                        source_scope="saved_worktree",
                        role="related_candidate",
                        line_start=start,
                        line_end=entry["lines"][-1]["line"],
                        reasons=reasons,
                        generation_id=generation,
                        truncated=entry["lines"][-1]["line"] < end,
                    )
                )
            except ServiceError as error:
                if error.code == "CONTEXT_TIMEOUT":
                    raise
                omitted.append(dict(path=path, reason=f"Related candidate excluded: {error.code}."))
        try:
            self.source.assert_generation(repository_id, generation)
        except ServiceError:
            context["related"] = []
            items[:] = [item for item in items if item["role"] != "related_candidate"]
            limitations.append("Index changed during collection; related excerpts were discarded.")
        limitations.append(
            "Related excerpts are opt-in saved-worktree candidates, even for staged reviews; only currently tracked, included Python files are used automatically. Search ranks names/identifier overlap, not resolved dependencies."
        )
        return generation

    def recheck(self, repository_id, selection, cancel):
        unknown = False
        for item in selection.get("items", []):
            if item["role"] != "related_candidate":
                continue
            try:
                self.source.current_text(
                    repository_id, item["path"], item["content_hash"], lambda: checkpoint(cancel)
                )
            except ServiceError as error:
                if error.code in {
                    "SOURCE_CHANGED",
                    "SOURCE_UNAVAILABLE",
                    "INVALID_SELECTION",
                    "INDEX_INPUTS_CHANGED",
                }:
                    return True
                unknown = True
        return None if unknown else False
