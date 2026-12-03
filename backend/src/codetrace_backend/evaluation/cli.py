import json
import os
from pathlib import Path

from ..errors import ServiceError
from ..files import open_private
from .datasets import DATASETS, dataset_summary, load_dataset
from .runner import run_dataset

MAX_REPORT_BYTES = 4 * 1024 * 1024


def add_commands(commands):
    command = commands.add_parser(
        "evaluations", help="Evaluate bundled synthetic fixtures offline; no running service"
    )
    actions = command.add_subparsers(dest="evaluation_action", required=True)
    actions.add_parser("datasets", help="List bundled dataset metadata and label limitations")
    show = actions.add_parser(
        "dataset", help="Inspect case labels, anchors and split assignments without source"
    )
    show.add_argument("dataset_id", choices=tuple(DATASETS))
    run = actions.add_parser(
        "run", help="Run the deterministic reviewer against disposable fixture repositories"
    )
    run.add_argument("dataset_id", choices=tuple(DATASETS))
    run.add_argument("--split", choices=("development", "held_out", "all"), default="development")
    run.add_argument("--timeout", type=int, choices=range(1, 301), default=60, metavar="SECONDS")
    run.add_argument(
        "--output",
        type=Path,
        help="Create a new private JSON report; existing destinations are never overwritten",
    )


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


def execute(args) -> tuple[dict, int]:
    if args.evaluation_action == "datasets":
        return {
            "datasets": [dataset_summary(*load_dataset(identifier)) for identifier in DATASETS]
        }, 0
    dataset, digest = load_dataset(args.dataset_id)
    if args.evaluation_action == "dataset":
        return dataset_summary(dataset, digest, include_cases=True), 0
    if args.output and (args.output.exists() or args.output.is_symlink()):
        raise ServiceError(
            "EVALUATION_OUTPUT_EXISTS",
            "Choose a new report path; existing files are never overwritten.",
        )
    report = run_dataset(dataset, digest, args.split, timeout_seconds=args.timeout)
    encoded = encode_report(report)
    if args.output:
        write_report(args.output, encoded)
    return report, 0 if report["status"] == "completed" else 2
