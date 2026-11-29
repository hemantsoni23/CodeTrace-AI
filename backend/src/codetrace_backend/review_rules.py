import ast
import threading
from collections import defaultdict
from pathlib import PurePosixPath
from uuid import uuid4

from .errors import ServiceError
from .jobs_store import fingerprint
from .schemas import Finding, ReviewResult

MAX_AST_NODES = 50_000
MAX_FINDINGS = 100


class ReviewCancelled(Exception):
    pass


def checkpoint(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise ReviewCancelled()


def handlers(source: str, cancel: threading.Event) -> dict:
    tree = ast.parse(source)
    result = defaultdict(list)
    pending = [(tree, ())]
    seen = 0
    while pending:
        checkpoint(cancel)
        node, scope = pending.pop()
        seen += 1
        if seen > MAX_AST_NODES:
            raise ValueError("AST node limit")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = (*scope, node.name)
        if (
            isinstance(node, ast.ExceptHandler)
            and node.type is None
            and len(node.body) == 1
            and isinstance(node.body[0], ast.Pass)
        ):
            result[scope].append(node)
        pending.extend((child, scope) for child in ast.iter_child_nodes(node))
    return result


def analyze(snapshot: dict, cancel: threading.Event) -> dict:
    findings, skipped = [], []
    analyzed = 0
    limitations = list(snapshot["limitations"])
    limitations.append(
        "PY001 only checks newly introduced bare except handlers with a pass-only body; it does not prove a runtime bug or code safety."
    )
    limitations.append(
        "Existing matching handlers are counted within enclosing named scopes. This is a conservative heuristic: moves, renames, or replacements can be missed or misclassified."
    )
    for file in snapshot["files"]:
        checkpoint(cancel)
        reason = file["skip_reason"]
        if len(findings) >= MAX_FINDINGS:
            reason = "The finding cap was reached; no checks ran for this file."
        if not reason and not file["added_lines"]:
            reason = "No added after-side lines; deleted-only content is not checked by PY001."
        if reason:
            skipped.append({"path": file["path"], "reason": reason})
            continue
        try:
            after = handlers(file["after"], cancel)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            skipped.append(
                {
                    "path": file["path"],
                    "reason": "After-side Python could not be parsed within the AST bounds; no rule ran for this file.",
                }
            )
            continue
        try:
            before = handlers(file["before"], cancel)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            skipped.append(
                {
                    "path": file["path"],
                    "reason": "Before-side Python could not be parsed within the AST bounds; introduction cannot be established.",
                }
            )
            continue
        analyzed += 1
        added = set(file["added_lines"])
        for scope, candidates in after.items():
            unchanged = [
                node
                for node in candidates
                if not added.intersection(range(node.lineno, node.end_lineno + 1))
            ]
            remaining = max(0, len(before.get(scope, [])) - len(unchanged))
            changed = sorted(
                (
                    node
                    for node in candidates
                    if added.intersection(range(node.lineno, node.end_lineno + 1))
                ),
                key=lambda node: node.lineno,
            )
            for node in changed[remaining:]:
                findings.append(
                    {
                        "path": file["path"],
                        "line_start": node.lineno,
                        "line_end": node.end_lineno,
                    }
                )
                if len(findings) >= MAX_FINDINGS:
                    limitations.append("Findings were limited to the first 100 candidates.")
                    break
            if len(findings) >= MAX_FINDINGS:
                break
    if skipped:
        limitations.append("Some changed files were skipped; inspect the per-file reasons.")
    return {
        "candidates": findings,
        "summary": "Checks completed." if analyzed else "No checks ran for this snapshot.",
        "files_considered": len(snapshot["files"]),
        "files_analyzed": analyzed,
        "checks_run": analyzed,
        "skipped": skipped,
        "limitations": list(dict.fromkeys(limitations)),
    }


def validate_result(snapshot: dict, result: dict, cancel: threading.Event) -> dict:
    files = {file["path"]: file for file in snapshot["files"]}
    findings, seen = [], set()
    locations = {}
    candidates = result.pop("candidates")
    if len(candidates) > MAX_FINDINGS:
        raise ServiceError("FINDING_VALIDATION_FAILED", "A rule exceeded the finding limit.", 500)
    for candidate in candidates:
        checkpoint(cancel)
        path = candidate["path"]
        file = files.get(path)
        start, end = candidate["line_start"], candidate["line_end"]
        if (
            not file
            or file["skip_reason"]
            or PurePosixPath(path).is_absolute()
            or any(part in {"..", ".git"} for part in path.replace("\\", "/").split("/"))
            or type(start) is not int
            or type(end) is not int
            or not 1 <= start <= end <= len(file["after"].splitlines())
            or not set(file["added_lines"]).intersection(range(start, end + 1))
        ):
            raise ServiceError(
                "FINDING_VALIDATION_FAILED",
                "A rule returned a location outside the analyzed snapshot.",
                500,
            )
        if path not in locations:
            locations[path] = {
                (node.lineno, node.end_lineno)
                for values in handlers(file["after"], cancel).values()
                for node in values
            }
        if (start, end) not in locations[path]:
            raise ServiceError(
                "FINDING_VALIDATION_FAILED", "Rule evidence does not match the analyzed AST.", 500
            )
        identity = fingerprint(["PY001", 1, snapshot["snapshot_hash"], path, start, end])
        if identity in seen:
            continue
        seen.add(identity)
        findings.append(
            Finding(
                id=uuid4(),
                fingerprint=identity,
                snapshot_hash=snapshot["snapshot_hash"],
                path=path,
                line_start=start,
                line_end=end,
                title="New bare exception handler silently ignores errors",
                description="This changed handler catches all exceptions and only passes. Unexpected failures may be hidden; this is a review warning, not proof of a runtime bug.",
                evidence="AST pattern: bare except handler with a single pass statement on changed after-side lines. Source text is not retained.",
                suggested_action="Catch specific expected exceptions and handle or re-raise them; document any intentional suppression.",
            ).model_dump(mode="json")
        )
    result["summary"] = (
        f"{len(findings)} warning(s) from PY001; review the evidence."
        if findings
        else "No findings from the checks that ran."
        if result["checks_run"]
        else "No checks ran for this snapshot."
    )
    return ReviewResult(**result, findings=findings).model_dump(mode="json")
