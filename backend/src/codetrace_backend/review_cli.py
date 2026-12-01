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
    start.add_argument(
        "--provider", choices=("deterministic", "local_model"), default="deterministic"
    )
    start.add_argument(
        "--context-mode", choices=("diff_only", "diff_ast", "related"), default="diff_only"
    )
    start.add_argument("--max-related-files", type=int, default=3)
    start.add_argument("--model")
    start.add_argument("--runtime-url", default="http://127.0.0.1:11434")
    start.add_argument("--model-timeout", type=int, default=90)
    start.add_argument("--model-context-bytes", type=int, default=8192)
    start.add_argument(
        "--confirm-local-only",
        action="store_true",
        help="Confirm the runtime has cloud features disabled",
    )
    inspect = actions.add_parser(
        "provider",
        parents=[common],
        help="Inspect local runtime readiness and installed models; no code is sent",
    )
    inspect.add_argument("--runtime-url", default="http://127.0.0.1:11434")
    inspect.add_argument("--model")
    inspect.add_argument("--confirm-local-only", action="store_true")
    jobs = commands.add_parser(
        "jobs", help="Inspect persisted review jobs and request cancel/retry"
    )
    job_actions = jobs.add_subparsers(dest="job_action", required=True)
    comparison = job_actions.add_parser(
        "compare",
        parents=[common],
        help="Compare two completed saved runs; no current source or model call",
    )
    comparison.add_argument("baseline_id", type=UUID)
    comparison.add_argument("candidate_id", type=UUID)
    listing = job_actions.add_parser("list", parents=[common])
    listing.add_argument("--repository-id", type=UUID)
    listing.add_argument(
        "--status", choices=("queued", "running", "completed", "failed", "cancelled", "interrupted")
    )
    listing.add_argument("--scope", choices=("staged", "unstaged", "untracked"))
    listing.add_argument("--created-from")
    listing.add_argument("--created-before")
    listing.add_argument("--limit", type=int, default=20)
    listing.add_argument("--offset", type=int, default=0)
    for action in ("show", "wait", "cancel", "retry", "delete", "show-feedback", "feedback"):
        command = job_actions.add_parser(action, parents=[common])
        command.add_argument("job_id", type=UUID)
        if action == "delete":
            command.add_argument("--yes", action="store_true")
        if action == "feedback":
            command.add_argument("finding_id", type=UUID)
            command.add_argument(
                "--rating", choices=("useful", "not_useful", "unresolved"), required=True
            )
        if action == "wait":
            command.add_argument("--timeout", type=wait_timeout, default=30)
        if action == "retry":
            command.add_argument("--idempotency-key")

    history = commands.add_parser(
        "history", help="Manage finished review data and opt-in automatic retention"
    )
    actions = history.add_subparsers(dest="history_action", required=True)
    for action in ("retention", "configure", "prune", "clear"):
        command = actions.add_parser(action, parents=[common])
        if action != "retention":
            command.add_argument("--yes", action="store_true")
        if action == "configure":
            command.add_argument("--max-age-days", type=int)
            command.add_argument("--max-terminal-jobs", type=int)
        if action == "clear":
            command.add_argument("--repository-id", type=UUID)


def execute(client, args) -> dict:
    if args.command == "history":
        action = args.history_action
        if action != "retention" and not args.yes:
            raise ServiceError(
                "CONFIRMATION_REQUIRED",
                "Use --yes to confirm history deletion or automatic retention. Backups are separate.",
            )
        if action == "clear":
            query = (
                "?" + urlencode({"repository_id": str(args.repository_id)})
                if args.repository_id
                else ""
            )
            return client.request("DELETE", "/api/v1/jobs" + query)
        if action == "prune":
            return client.request("POST", "/api/v1/history/prune")
        return client.request(
            "PUT" if action == "configure" else "GET",
            "/api/v1/history/retention",
            payload={"max_age_days": args.max_age_days, "max_terminal_jobs": args.max_terminal_jobs}
            if action == "configure"
            else None,
        )
    if args.command == "reviews":
        if args.review_action == "provider":
            return client.request(
                "POST",
                "/api/v1/providers/local-model/inspect",
                timeout=15,
                payload={
                    "runtime_url": args.runtime_url,
                    "model": args.model,
                    "local_only": args.confirm_local_only,
                },
            )
        options = (
            {
                "runtime_url": args.runtime_url,
                "model": args.model,
                "local_only": args.confirm_local_only,
                "timeout_seconds": args.model_timeout,
                "max_context_bytes": args.model_context_bytes,
            }
            if args.provider == "local_model"
            else None
        )
        if args.provider == "deterministic" and (args.model or args.confirm_local_only):
            raise ServiceError(
                "INVALID_CONFIG", "Choose --provider local_model when passing model configuration."
            )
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
                "provider": args.provider,
                "local_model": options,
                "context": {"mode": args.context_mode, "max_related_files": args.max_related_files},
            },
        )
    if args.job_action == "compare":
        return client.request(
            "GET",
            "/api/v1/reviews/compare?"
            + urlencode(
                {"baseline_id": str(args.baseline_id), "candidate_id": str(args.candidate_id)}
            ),
            response_limit=4 * 1024 * 1024,
        )
    if args.job_action == "list":
        query = {"limit": args.limit, "offset": args.offset}
        if args.repository_id:
            query["repository_id"] = str(args.repository_id)
        for key in ("status", "scope", "created_from", "created_before"):
            if value := getattr(args, key):
                query[key] = value
        return client.request(
            "GET", "/api/v1/jobs?" + urlencode(query), response_limit=4 * 1024 * 1024
        )
    endpoint = f"/api/v1/jobs/{args.job_id}"
    if args.job_action == "delete":
        if not args.yes:
            raise ServiceError(
                "CONFIRMATION_REQUIRED",
                "Use --yes to delete this finished review and its findings/feedback. Backups are separate.",
            )
        return client.request("DELETE", endpoint)
    if args.job_action == "show-feedback":
        return client.request("GET", endpoint + "/feedback")
    if args.job_action == "feedback":
        return client.request(
            "PUT",
            endpoint + f"/findings/{args.finding_id}/feedback",
            payload={"rating": args.rating},
        )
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
