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
    start.add_argument("--idempotency-key")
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

    if action == "catalog":
        return request(
            "GET",
            "/evaluation-datasets"
            + ("/" + quote(args.dataset_id, safe="") if args.dataset_id else ""),
        )
    if action == "start":
        return request(
            "POST",
            "/evaluations",
            idempotency_key=args.idempotency_key or str(uuid4()),
            payload={
                "dataset_id": args.dataset_id,
                "split": args.split,
                "timeout_seconds": args.timeout,
                "expected_sha256": args.expected_sha256,
            },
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
