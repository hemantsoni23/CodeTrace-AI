from urllib.parse import urlencode
from uuid import UUID

from ..errors import ServiceError


def add_commands(commands, common):
    actions = commands.add_parser(
        "provenance", help="Inspect exact-snapshot source labels; no agent hooks"
    ).add_subparsers(dest="provenance_action", required=True)
    for action in ("show", "label", "list", "delete"):
        command = actions.add_parser(action, parents=[common])
        command.add_argument("label_id" if action == "delete" else "repository_id", type=UUID)
        if action in {"show", "label"}:
            command.add_argument(
                "--scope", choices=("staged", "unstaged", "untracked"), default="unstaged"
            )
            command.add_argument(
                "--path", action="append", default=[], help="Explicit untracked selection"
            )
            command.add_argument("--snapshot-hash", required=action == "label")
        if action == "label":
            command.add_argument("file")
            command.add_argument(
                "--label", choices=("user_labelled_human", "user_labelled_ai"), required=True
            )
            command.add_argument("--line-start", type=int)
            command.add_argument("--line-end", type=int)
        if action == "list":
            command.add_argument("--limit", type=int, default=50)
            command.add_argument("--offset", type=int, default=0)
            command.add_argument("--snapshot-hash")
        if action == "delete":
            command.add_argument("--yes", action="store_true")


def execute(client, args):
    action = args.provenance_action
    if action == "delete":
        if not args.yes:
            raise ServiceError(
                "CONFIRMATION_REQUIRED",
                "Use --yes to delete this source label; backups remain separate.",
            )
        return client.request("DELETE", f"/api/v1/provenance/labels/{args.label_id}")
    base = f"/api/v1/repositories/{args.repository_id}/provenance"
    if action == "list":
        query = dict(limit=args.limit, offset=args.offset)
        if args.snapshot_hash:
            query["snapshot_hash"] = args.snapshot_hash
        return client.request(
            "GET", base + "/labels?" + urlencode(query), response_limit=4 * 1024 * 1024
        )
    if action == "show":
        query = dict(scope=args.scope, path=args.path)
        if args.snapshot_hash:
            query["snapshot_hash"] = args.snapshot_hash
        return client.request(
            "GET",
            base + "?" + urlencode(query, doseq=True),
            timeout=30,
            response_limit=4 * 1024 * 1024,
        )
    if (args.line_start is None) != (args.line_end is None):
        raise ServiceError(
            "INVALID_SELECTION",
            "Provide both --line-start and --line-end, or neither for a file-change label.",
        )
    return client.request(
        "POST",
        "/api/v1/provenance/labels",
        payload=dict(
            repository_id=str(args.repository_id),
            scope=args.scope,
            paths=args.path,
            snapshot_hash=args.snapshot_hash,
            path=args.file,
            label=args.label,
            range=dict(start=args.line_start, end=args.line_end)
            if args.line_start is not None
            else None,
        ),
        timeout=30,
    )
