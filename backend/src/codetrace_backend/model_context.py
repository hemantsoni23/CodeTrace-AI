import json
import threading

from .review_rules import checkpoint


def encode_context(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def collect_context(
    snapshot: dict, budget: int, cancel: threading.Event
) -> tuple[dict, list[dict], list[str]]:
    context = {"scope": snapshot["scope"], "snapshot_hash": snapshot["snapshot_hash"], "files": []}
    skipped, limitations = [], list(snapshot["limitations"])
    truncated = False
    for file in snapshot["files"]:
        checkpoint(cancel)
        if file["skip_reason"] or not file["added_lines"]:
            skipped.append(
                {
                    "path": file["path"],
                    "reason": file["skip_reason"]
                    or "No added after-side evidence for local-model review.",
                }
            )
            continue
        entry = {"path": file["path"], "after": [], "before": [], "added_lines": []}
        context["files"].append(entry)
        after = file["after"].splitlines()
        positions = set()
        for line in file["added_lines"][:200]:
            positions.update(range(max(1, line - 2), min(len(after), line + 2) + 1))
        added = set(file["added_lines"])
        for line in sorted(positions):
            checkpoint(cancel)
            text = after[line - 1]
            if len(text.encode()) > budget:
                truncated = True
                continue
            entry["after"].append({"line": line, "text": text})
            if line in added:
                entry["added_lines"].append(line)
            if len(encode_context(context).encode()) > budget:
                entry["after"].pop()
                if line in added:
                    entry["added_lines"].pop()
                truncated = True
                break
        if not entry["added_lines"]:
            context["files"].pop()
            skipped.append(
                {
                    "path": file["path"],
                    "reason": "No changed evidence fit the local-model context budget.",
                }
            )
            continue
        before = file["before"].splitlines()
        old_positions = set()
        for hunk in file["hunks"][:200]:
            start = max(1, hunk["old_start"] - 2)
            old_positions.update(
                range(
                    start, min(len(before), hunk["old_start"] + min(hunk["old_count"], 20) + 2) + 1
                )
            )
        for line in sorted(old_positions):
            checkpoint(cancel)
            text = before[line - 1]
            if len(text.encode()) > budget:
                truncated = True
                continue
            entry["before"].append({"line": line, "text": text})
            if len(encode_context(context).encode()) > budget:
                entry["before"].pop()
                truncated = True
                break
        if len(added) > 200 or len(file["hunks"]) > 200:
            truncated = True
    if truncated:
        limitations.append(
            "Model context was truncated by byte/line/hunk limits; only supplied numbered after-side lines can support findings."
        )
    limitations.append(
        "Diff-only local-model review uses bounded changed-line excerpts, not a whole-file/repository index. Location validation does not prove a finding is correct; review the suggestion yourself."
    )
    return context, skipped, list(dict.fromkeys(limitations))
