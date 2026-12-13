import os
import platform
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from codetrace.errors import ReviewError
from codetrace.models import CollectionLimits
from codetrace.repository import Repository

from .. import __version__
from ..errors import ServiceError
from ..review_rules import ReviewCancelled, analyze, checkpoint, validate_result
from .datasets import EvaluationCase, EvaluationDataset, dataset_summary
from .scoring import MATCHING_POLICY, aggregate, score_case


def git(root: Path, *arguments: str, timeout: float = 15) -> bytes:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_LITERAL_PATHSPECS="1",
        LC_ALL="C",
    )
    try:
        result = subprocess.run(
            ["git", "-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false", *arguments],
            cwd=root,
            env=environment,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode:
            raise ServiceError("EVALUATION_GIT_FAILED", "Could not prepare the synthetic fixture.")
        return result.stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ServiceError(
            "EVALUATION_GIT_FAILED", "Git is unavailable or exceeded its deadline."
        ) from exc


def collect_case(case: EvaluationCase, root: Path, check) -> dict:
    check()
    git(root, "init", "--quiet", "--template=", "--initial-branch=main", ".")
    for file in case.files:
        check()
        path = root / file.path
        path.parent.mkdir(parents=True, exist_ok=True)
        if file.before is not None:
            path.write_bytes(file.before.encode("utf-8"))
    git(root, "add", "--all", "--", ".")
    for file in case.files:
        check()
        path = root / file.path
        if file.after is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(file.after.encode("utf-8"))
            if file.before is None:
                git(root, "add", "--intent-to-add", "--", file.path)
    check()
    collected = Repository(
        root, limits=CollectionLimits(**case.limits.model_dump()), check_cancel=check
    ).collect("unstaged")
    return {
        "snapshot_hash": collected.snapshot_hash,
        "limitations": collected.limitations,
        "files": [file.to_dict() for file in collected.changes],
    }


def run_dataset(
    dataset: EvaluationDataset,
    digest: str,
    split: str = "development",
    *,
    timeout_seconds: int = 60,
    cancel: threading.Event | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> dict:
    if (
        split not in {"development", "held_out", "all"}
        or type(timeout_seconds) is not int
        or not 1 <= timeout_seconds <= 300
    ):
        raise ServiceError(
            "EVALUATION_OPTIONS_INVALID", "Choose a dataset split and a 1–300 second deadline."
        )
    selected = [case for case in dataset.cases if split == "all" or case.split == split]
    if not selected:
        raise ServiceError("EVALUATION_SPLIT_EMPTY", "The selected dataset split has no cases.")
    cancel = cancel if cancel is not None else threading.Event()
    try:
        git_version = (
            git(Path(tempfile.gettempdir()), "--version")
            .decode("ascii", errors="replace")
            .strip()[:128]
        )
    except ServiceError:
        git_version = "unavailable"
    started_at = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    deadline = started + timeout_seconds
    outcomes, stopped = [], None

    def check():
        checkpoint(cancel)
        if time.monotonic() >= deadline:
            raise ServiceError("EVALUATION_TIMEOUT", "The total evaluation deadline expired.")

    for case in selected:
        snapshot = {"files": []}
        findings, skipped, limitations = [], [], []
        status, error_code, checks = "not_run", stopped, 0
        case_started = time.monotonic()
        if stopped is None:
            try:
                check()
                with tempfile.TemporaryDirectory(prefix=f"codetrace-eval-{case.id}-") as temporary:
                    root = Path(temporary).resolve()
                    snapshot = collect_case(case, root, check)
                    check()
                    result = validate_result(snapshot, analyze(snapshot, cancel), cancel)
                    check()
                    findings, skipped, checks = (
                        result["findings"],
                        result["skipped"],
                        result["checks_run"],
                    )
                    limitations = result["limitations"]
                status = "completed"
            except (ReviewCancelled, KeyboardInterrupt):
                cancel.set()
                stopped = error_code = "EVALUATION_CANCELLED"
                status = "cancelled"
            except (ServiceError, ReviewError, OSError) as error:
                error_code = getattr(error, "code", "EVALUATION_CASE_FAILED")
                status = "failed"
                if error_code == "EVALUATION_TIMEOUT":
                    stopped = error_code
            except Exception:
                status, error_code = "failed", "EVALUATION_CASE_FAILED"
        if status != "completed":
            findings, skipped, checks = [], [], 0
            limitations = ["This case did not complete; no partial findings are scored."]
        outcomes.append(
            {
                "id": case.id,
                "split": case.split,
                "label": case.label,
                "status": status,
                "error_code": error_code,
                "duration_ms": round((time.monotonic() - case_started) * 1000, 3)
                if status != "not_run"
                else 0,
                "snapshot_hash": snapshot.get("snapshot_hash"),
                "limits": case.limits.model_dump(),
                "checks_run": checks,
                "skipped": skipped,
                "limitations": limitations,
                "files": [
                    {
                        "path": file["path"],
                        "status": file["status"],
                        "old_path": file["old_path"],
                        "added_lines": file["added_lines"],
                        "skip_reason": file["skip_reason"],
                    }
                    for file in snapshot["files"]
                ],
                "findings": findings,
                "score": score_case(case, findings, snapshot),
            }
        )
        if progress and status != "not_run":
            progress(len(outcomes), len(selected))
    status = (
        "completed_with_errors"
        if any(case["status"] == "failed" for case in outcomes)
        else "completed"
    )
    if stopped:
        status = "cancelled" if stopped == "EVALUATION_CANCELLED" else "timed_out"
    return {
        "format_version": 1,
        "id": str(uuid4()),
        "status": status,
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "duration_ms": round((time.monotonic() - started) * 1000, 3),
        "dataset": dataset_summary(dataset, digest),
        "split": split,
        "configuration": {
            "provider": "deterministic",
            "rules": {"PY001": 1},
            "context_mode": "not_applicable",
            "scope": "unstaged",
            "timeout_seconds": timeout_seconds,
        },
        "environment": {
            "backend_version": __version__,
            "engine_version": version("codetrace-engine"),
            "python": platform.python_version(),
            "git": git_version,
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "matching_policy": MATCHING_POLICY,
        "metric_basis": "Draft synthetic labels; exact rule/version/path/range proxy, not independently judged finding usefulness.",
        "limitations": [
            "Development is the default split. The designated held-out split is public, implementation-authored and not an independent blind benchmark.",
            "Duplicates beyond one exact issue match are false positives; partial ranges receive no credit. Ambiguous labels are unscored.",
            "Known issues remain in recall denominators when skipped, failed, cancelled or not run. Inspect completion and coverage with scores.",
            "Only PY001 runs. Other issue kinds remain misses. No model/context-mode comparison is implemented by this offline runner.",
            "Synthetic Git indexes are created without commits. This is not a committed-history or staged-review benchmark.",
            "Durations include fixture preparation, Git collection, analysis and cleanup; UUIDs, timestamps and timings vary between runs.",
            "Reports omit source/diffs, prompts, absolute workspace paths and credentials. Provenance is not evaluated.",
        ],
        "metrics": aggregate(outcomes),
        "provenance": {
            "status": "not_evaluated",
            "coverage": None,
            "accuracy": None,
            "unknown_rate": None,
            "ambiguity_rate": None,
        },
        "cases": outcomes,
    }
