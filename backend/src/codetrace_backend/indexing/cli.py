import time
from urllib.parse import urlencode
from uuid import UUID, uuid4

from ..errors import ServiceError
from ..jobs_store import TERMINAL
from ..review_cli import wait_timeout


def add_commands(commands, common):
    command = commands.add_parser(
        "index", help="Build and inspect bounded saved-Python index metadata"
    )
    actions = command.add_subparsers(dest="index_action", required=True)
    for action in ("start", "status", "files", "file", "clear", "search", "source", "context"):
        parser = actions.add_parser(action, parents=[common])
        parser.add_argument("repository_id", type=UUID)
        if action == "start":
            parser.add_argument("--untracked-path", action="append", default=[])
            parser.add_argument("--max-files", type=int, default=1000)
            parser.add_argument("--max-file-bytes", type=int, default=524288)
            parser.add_argument("--max-total-bytes", type=int, default=16777216)
            parser.add_argument("--deadline", type=int, default=60)
            parser.add_argument("--idempotency-key")
        elif action == "files":
            parser.add_argument("--limit", type=int, default=50)
            parser.add_argument("--offset", type=int, default=0)
        elif action == "file":
            parser.add_argument("path")
        elif action == "search":
            parser.add_argument("query")
            parser.add_argument(
                "--kind", choices=("all", "filename", "symbol", "lexical"), default="all"
            )
            parser.add_argument("--limit", type=int, default=20)
            parser.add_argument("--offset", type=int, default=0)
        elif action == "source":
            parser.add_argument("path")
            parser.add_argument("--generation-id", type=UUID, required=True)
            parser.add_argument("--content-hash", required=True)
            parser.add_argument("--line-start", type=int, default=1)
            parser.add_argument("--line-end", type=int, default=80)
        elif action == "context":
            parser.add_argument(
                "--scope", choices=("staged", "unstaged", "untracked"), default="unstaged"
            )
            parser.add_argument("--path", action="append", default=[])
            parser.add_argument("--snapshot-hash")
            parser.add_argument(
                "--mode", choices=("diff_only", "diff_ast", "related"), default="diff_only"
            )
            parser.add_argument("--max-bytes", type=int, default=8192)
            parser.add_argument("--max-related-files", type=int, default=3)
        elif action == "clear":
            parser.add_argument("--yes", action="store_true")
    for action in ("show", "wait", "cancel", "retry"):
        parser = actions.add_parser(action, parents=[common])
        parser.add_argument("job_id", type=UUID)
        if action == "wait":
            parser.add_argument("--timeout", type=wait_timeout, default=90)
        if action == "retry":
            parser.add_argument("--idempotency-key")


def execute(client, args):
    action = args.index_action
    if action in {"show", "wait", "cancel", "retry"}:
        endpoint = f"/api/v1/index-jobs/{args.job_id}"
        if action in {"cancel", "retry"}:
            return client.request(
                "POST",
                endpoint + "/" + action,
                idempotency_key=(args.idempotency_key or str(uuid4()))
                if action == "retry"
                else None,
            )
        if action == "show":
            return client.request("GET", endpoint)
        deadline = time.monotonic() + args.timeout
        while True:
            job = client.request("GET", endpoint)
            if job["status"] in TERMINAL:
                return job
            if time.monotonic() >= deadline:
                raise ServiceError(
                    "WAIT_TIMEOUT",
                    "Index job remains pending. Poll again; no cancellation was requested.",
                )
            time.sleep(min(0.1, max(0, deadline - time.monotonic())))
    root = f"/api/v1/repositories/{args.repository_id}"
    if action == "search":
        return client.request(
            "GET",
            root
            + "/search?"
            + urlencode(dict(q=args.query, kind=args.kind, limit=args.limit, offset=args.offset)),
            response_limit=4 * 1024 * 1024,
        )
    if action == "source":
        return client.request(
            "GET",
            root
            + "/source?"
            + urlencode(
                dict(
                    path=args.path,
                    generation_id=str(args.generation_id),
                    content_hash=args.content_hash,
                    line_start=args.line_start,
                    line_end=args.line_end,
                )
            ),
            timeout=20,
        )
    if action == "context":
        return client.request(
            "POST",
            root + "/context/preview",
            payload=dict(
                scope=args.scope,
                paths=args.path,
                snapshot_hash=args.snapshot_hash,
                context=dict(mode=args.mode, max_related_files=args.max_related_files),
                max_bytes=args.max_bytes,
            ),
            timeout=30,
        )
    endpoint = root + "/index"
    if action == "start":
        return client.request(
            "POST",
            endpoint,
            idempotency_key=args.idempotency_key or str(uuid4()),
            payload={
                "untracked_paths": args.untracked_path,
                "limits": {
                    "max_files": args.max_files,
                    "max_file_bytes": args.max_file_bytes,
                    "max_total_bytes": args.max_total_bytes,
                    "timeout_seconds": args.deadline,
                },
            },
        )
    if action == "clear":
        if not args.yes:
            raise ServiceError(
                "CONFIRMATION_REQUIRED",
                "Use --yes to clear this repository's index metadata and finished index jobs. Backups are separate.",
            )
        return client.request("DELETE", endpoint)
    if action == "files":
        endpoint += "/files?" + urlencode({"limit": args.limit, "offset": args.offset})
    elif action == "file":
        endpoint += "/file?" + urlencode({"path": args.path})
    return client.request("GET", endpoint, response_limit=4 * 1024 * 1024)
