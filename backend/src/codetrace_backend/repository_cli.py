import argparse
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from .client import LocalClient
from .errors import ServiceError


def add_commands(commands, common: argparse.ArgumentParser) -> None:
    repositories = commands.add_parser(
        "repositories", help="Manage explicitly trusted local repositories"
    )
    actions = repositories.add_subparsers(dest="repository_action", required=True)
    register = actions.add_parser("register", parents=[common])
    register.add_argument("root", type=Path)
    register.add_argument("--trust", action="store_true", required=True)
    register.add_argument("--name")
    register.add_argument("--make-active", action="store_true")
    register.add_argument("--exclude", action="append", default=[])
    register.add_argument("--max-files", type=int, default=20)
    register.add_argument("--max-file-bytes", type=int, default=512 * 1024)
    register.add_argument("--max-context-bytes", type=int, default=200 * 1024)
    listing = actions.add_parser("list", parents=[common])
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--offset", type=int, default=0)
    actions.add_parser("active", parents=[common])
    select = actions.add_parser("select", parents=[common])
    select.add_argument("repository_id", type=UUID, nargs="?")
    select.add_argument("--clear", action="store_true")
    for name in ("show", "remove", "changes", "diff"):
        action = actions.add_parser(name, parents=[common])
        action.add_argument("repository_id", type=UUID)
        if name in {"changes", "diff"}:
            action.add_argument(
                "--scope", choices=("staged", "unstaged", "untracked"), default="unstaged"
            )
            action.add_argument("--path", action="append", default=[])
        if name == "diff":
            action.add_argument("--snapshot-hash")


def execute(client: LocalClient, args) -> dict:
    base = "/api/v1/repositories"
    action = args.repository_action
    if action == "register":
        return client.request(
            "POST",
            base,
            timeout=30,
            payload={
                "root": str(args.root.expanduser().absolute()),
                "trusted": args.trust,
                "name": args.name,
                "make_active": args.make_active,
                "exclusions": args.exclude,
                "limits": {
                    "max_files": args.max_files,
                    "max_file_bytes": args.max_file_bytes,
                    "max_context_bytes": args.max_context_bytes,
                },
            },
        )
    if action == "list":
        return client.request(
            "GET", base + "?" + urlencode({"limit": args.limit, "offset": args.offset})
        )
    if action == "active":
        return client.request("GET", base + "/active")
    if action == "select":
        if bool(args.repository_id) == bool(args.clear):
            raise ServiceError("INVALID_SELECTION", "Choose one repository ID or --clear.")
        return client.request(
            "PUT",
            base + "/active",
            timeout=30,
            payload={"repository_id": str(args.repository_id) if args.repository_id else None},
        )
    path = f"{base}/{args.repository_id}"
    if action == "show":
        return client.request("GET", path, timeout=30)
    if action == "remove":
        client.request("DELETE", path)
        return {"removed": str(args.repository_id), "files_deleted": False}
    query = {"scope": args.scope, "path": args.path}
    if action == "diff" and args.snapshot_hash:
        query["snapshot_hash"] = args.snapshot_hash
    return client.request(
        "GET",
        path + f"/{action}?" + urlencode(query, doseq=True),
        timeout=30,
        response_limit=4 * 1024 * 1024,
    )
