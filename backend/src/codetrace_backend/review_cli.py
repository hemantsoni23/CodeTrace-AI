import argparse
import time
from urllib.parse import urlencode
from uuid import UUID, uuid4

from .errors import ServiceError
from .jobs_store import TERMINAL


def wait_timeout(value: str) -> float:
    number = float(value)
    if not 0 < number <= 300:
        raise argparse.ArgumentTypeError("Timeout must be greater than 0 and at most 300 seconds.")
    return number


def add_commands(commands, common):
    reviews = commands.add_parser("reviews", help="Submit a deterministic saved-change review")
    actions = reviews.add_subparsers(dest="review_action", required=True)
    start = actions.add_parser("start", parents=[common])
    start.add_argument("repository_id", type=UUID)
    start.add_argument("--scope", choices=("staged", "unstaged", "untracked"), default="unstaged")
    start.add_argument("--path", action="append", default=[])
    start.add_argument("--snapshot-hash")
    start.add_argument("--idempotency-key")
    jobs = commands.add_parser(
        "jobs", help="Inspect persisted review jobs and request cancel/retry"
    )
    job_actions = jobs.add_subparsers(dest="job_action", required=True)
    listing = job_actions.add_parser("list", parents=[common])
    listing.add_argument("--repository-id", type=UUID)
    listing.add_argument(
        "--status", choices=("queued", "running", "completed", "failed", "cancelled", "interrupted")
    )
    listing.add_argument("--limit", type=int, default=20)
    listing.add_argument("--offset", type=int, default=0)
    for action in ("show", "wait", "cancel", "retry"):
        command = job_actions.add_parser(action, parents=[common])
        command.add_argument("job_id", type=UUID)
        if action == "wait":
            command.add_argument("--timeout", type=wait_timeout, default=30)
        if action == "retry":
            command.add_argument("--idempotency-key")


def execute(client, args) -> dict:
    if args.command == "reviews":
        return client.request(
            "POST",
            "/api/v1/reviews",
            timeout=30,
            response_limit=4 * 1024 * 1024,
            idempotency_key=args.idempotency_key or str(uuid4()),
            payload={
                "repository_id": str(args.repository_id),
                "scope": args.scope,
                "paths": args.path,
                "snapshot_hash": args.snapshot_hash,
            },
        )
    if args.job_action == "list":
        query = {"limit": args.limit, "offset": args.offset}
        if args.repository_id:
            query["repository_id"] = str(args.repository_id)
        if args.status:
            query["status"] = args.status
        return client.request(
            "GET", "/api/v1/jobs?" + urlencode(query), response_limit=4 * 1024 * 1024
        )
    endpoint = f"/api/v1/jobs/{args.job_id}"
    if args.job_action in {"cancel", "retry"}:
        return client.request(
            "POST",
            endpoint + "/" + args.job_action,
            timeout=30,
            response_limit=4 * 1024 * 1024,
            idempotency_key=(args.idempotency_key or str(uuid4()))
            if args.job_action == "retry"
            else None,
        )
    if args.job_action == "show":
        return client.request("GET", endpoint, response_limit=4 * 1024 * 1024)
    deadline = time.monotonic() + args.timeout
    while True:
        job = client.request("GET", endpoint, response_limit=4 * 1024 * 1024)
        if job["status"] in TERMINAL:
            return job
        if time.monotonic() >= deadline:
            raise ServiceError(
                "WAIT_TIMEOUT",
                "The job is still pending. Poll again; no cancellation was requested.",
            )
        time.sleep(min(0.1, max(0, deadline - time.monotonic())))
