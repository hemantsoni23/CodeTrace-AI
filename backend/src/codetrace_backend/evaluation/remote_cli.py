import time
from pathlib import Path
from urllib.parse import quote, urlencode
from uuid import UUID, uuid4

from ..errors import ServiceError
from ..jobs_store import TERMINAL
from ..review_cli import wait_timeout
from .reporting import MAX_REPORT_BYTES, encode_report, write_report

OFFLINE_ACTIONS = {"datasets", "dataset", "run"}


def add_actions(actions, common):
    compare = actions.add_parser(
        "compare",
        parents=[common],
        help="Compare retained evaluation reports and current judgment revisions",
    )
    compare.add_argument("baseline_id", type=UUID)
    compare.add_argument("candidate_id", type=UUID)
    compare.add_argument("--output", type=Path, help="Create a new private comparison JSON export")
    catalog = actions.add_parser(
        "catalog", parents=[common], help="Inspect the running service's bundled datasets"
    )
    catalog.add_argument("--dataset-id")
    start = actions.add_parser(
        "start", parents=[common], help="Enqueue a persistent evaluation in the shared service"
    )
    start.add_argument("dataset_id")
    start.add_argument("--split", choices=("development", "held_out", "all"), default="development")
    start.add_argument("--timeout", type=int, default=60, metavar="SECONDS")
    start.add_argument("--expected-sha256")
    start.add_argument(
        "--case",
        action="append",
        dest="case_ids",
        default=[],
        help="Select a bundled case within the split; repeat to select several",
    )
    start.add_argument("--idempotency-key")
    start.add_argument(
        "--provider", choices=("deterministic", "local_model"), default="deterministic"
    )
    start.add_argument("--runtime-url", default="http://127.0.0.1:11434")
    start.add_argument("--model")
    start.add_argument("--confirm-local-only", action="store_true")
    start.add_argument("--model-timeout", type=int, default=90)
    start.add_argument("--max-context-bytes", type=int, default=8192)
    start.add_argument(
        "--context-mode", choices=("diff_only", "diff_ast", "related"), default="diff_only"
    )
    start.add_argument("--max-related-files", type=int, default=3)
    listing = actions.add_parser("list", parents=[common], help="List persisted evaluation jobs")
    listing.add_argument("--dataset-id")
    listing.add_argument("--split", choices=("development", "held_out", "all"))
    listing.add_argument(
        "--status", choices=("queued", "running", "completed", "failed", "cancelled", "interrupted")
    )
    listing.add_argument("--limit", type=int, default=20)
    listing.add_argument("--offset", type=int, default=0)
    for name in ("show", "wait", "cancel", "retry", "delete"):
        command = actions.add_parser(name, parents=[common])
        command.add_argument("evaluation_id", type=UUID)
        if name in {"show", "wait"}:
            command.add_argument(
                "--output", type=Path, help="Create a new private job/report JSON export"
            )
        if name == "wait":
            command.add_argument("--timeout", type=wait_timeout, default=30)
        if name == "retry":
            command.add_argument("--idempotency-key")
        if name == "delete":
            command.add_argument("--yes", action="store_true")


def execute(client, args):
    action = args.evaluation_action
    output = getattr(args, "output", None)
    if output and (output.exists() or output.is_symlink()):
        raise ServiceError(
            "EVALUATION_OUTPUT_EXISTS",
            "Choose a new report path; existing files are never overwritten.",
        )
    if action == "delete" and not args.yes:
        raise ServiceError(
            "CONFIRMATION_REQUIRED",
            "Use --yes to delete this finished evaluation. Independent exports and backups remain.",
        )
    status = client.request("GET", "/api/v1/status")
    if "evaluations" not in status.get("capabilities", []):
        raise ServiceError(
            "EVALUATION_UNSUPPORTED",
            "Persistent evaluations require backend 0.15.0 or later. Upgrade and restart the service.",
            409,
        )

    def request(method, path, **kwargs):
        return client.request(
            method, "/api/v1" + path, timeout=30, response_limit=MAX_REPORT_BYTES, **kwargs
        )

    if action == "compare":
        if "evaluation_comparison" not in status.get("capabilities", []):
            raise ServiceError(
                "EVALUATION_UNSUPPORTED",
                "Evaluation comparisons require backend 0.17.0 or later.",
                409,
            )
        report = request(
            "GET",
            "/evaluations/compare?"
            + urlencode({"baseline_id": args.baseline_id, "candidate_id": args.candidate_id}),
        )
        if output:
            write_report(output, encode_report(report))
        return report

    if action == "catalog":
        return request(
            "GET",
            "/evaluation-datasets"
            + ("/" + quote(args.dataset_id, safe="") if args.dataset_id else ""),
        )
    if action == "start":
        if args.provider == "local_model" and "evaluation_models" not in status.get(
            "capabilities", []
        ):
            raise ServiceError(
                "EVALUATION_UNSUPPORTED", "Model evaluations require backend 0.16.0 or later.", 409
            )
        from pydantic import ValidationError

        from .schemas import EvaluationCreate

        try:
            payload = EvaluationCreate.model_validate(
                {
                    "dataset_id": args.dataset_id,
                    "split": args.split,
                    "timeout_seconds": args.timeout,
                    "expected_sha256": args.expected_sha256,
                    "case_ids": args.case_ids,
                    "provider": args.provider,
                    "context": {
                        "mode": args.context_mode,
                        "max_related_files": args.max_related_files,
                    },
                    "local_model": {
                        "runtime_url": args.runtime_url,
                        "model": args.model,
                        "local_only": args.confirm_local_only,
                        "timeout_seconds": args.model_timeout,
                        "max_context_bytes": args.max_context_bytes,
                    }
                    if args.provider == "local_model"
                    else None,
                }
            ).model_dump(mode="json")
            if args.provider == "deterministic" and (
                args.model
                or args.confirm_local_only
                or args.runtime_url != "http://127.0.0.1:11434"
                or args.model_timeout != 90
                or args.max_context_bytes != 8192
            ):
                raise ValueError("Choose the local_model provider to use model settings")
        except (ValidationError, ValueError) as error:
            raise ServiceError(
                "EVALUATION_OPTIONS_INVALID",
                "Use explicit local-model settings and --confirm-local-only, or deterministic defaults; inspect evaluations start --help.",
            ) from error
        return request(
            "POST",
            "/evaluations",
            idempotency_key=args.idempotency_key or str(uuid4()),
            payload=payload,
        )
    if action == "list":
        query = {
            key: getattr(args, key)
            for key in ("dataset_id", "split", "status", "limit", "offset")
            if getattr(args, key) is not None
        }
        return request("GET", "/evaluations?" + urlencode(query))
    path = "/evaluations/" + str(args.evaluation_id)
    if action in {"cancel", "retry"}:
        return request(
            "POST",
            path + "/" + action,
            idempotency_key=(args.idempotency_key or str(uuid4())) if action == "retry" else None,
        )
    if action == "delete":
        return request("DELETE", path)
    job = request("GET", path)
    if action == "wait":
        deadline = time.monotonic() + args.timeout
        while job["status"] not in TERMINAL:
            if time.monotonic() >= deadline:
                raise ServiceError(
                    "WAIT_TIMEOUT",
                    "Evaluation remains queued or running. Waiting timed out without cancelling it.",
                    408,
                )
            time.sleep(min(0.2, max(0, deadline - time.monotonic())))
            job = request("GET", path)
    if output:
        write_report(output, encode_report(job))
    return job
