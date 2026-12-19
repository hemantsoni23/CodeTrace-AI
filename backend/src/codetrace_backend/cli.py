import argparse
import errno
import json
import os
import socket
import sys
import time
from pathlib import Path

import uvicorn

from . import API_VERSION, __version__
from .app import create_app
from .client import LocalClient
from .config import Settings, default_data_dir
from .errors import ServiceError
from .evaluation.cli import add_commands as add_evaluation_commands
from .evaluation.cli import execute as execute_evaluation
from .evaluation.remote_cli import OFFLINE_ACTIONS
from .evaluation.remote_cli import execute as execute_remote_evaluation
from .files import read_token
from .indexing.cli import add_commands as add_index_commands
from .indexing.cli import execute as execute_index
from .provenance.cli import add_commands as add_provenance_commands
from .provenance.cli import execute as execute_provenance
from .repository_cli import add_commands, execute
from .review_cli import add_commands as add_review_commands
from .review_cli import execute as execute_review
from .runtime import read_runtime, service_instance
from .storage import Database


def start(settings: Settings) -> None:
    with service_instance(settings) as instance:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind(("127.0.0.1", settings.port))
            except OSError as exc:
                if exc.errno == errno.EADDRINUSE:
                    raise ServiceError(
                        "PORT_IN_USE", "The configured port is in use. Choose another --port."
                    ) from exc
                raise
            listener.listen(128)

            def ready():
                instance.publish()
                print(f"CodeTrace service: {settings.origin}", flush=True)
                print(f"Local token file: {settings.token_file}", flush=True)

            def shutdown():
                server.should_exit = True

            app = create_app(
                settings,
                instance.token,
                instance_id=instance.instance_id,
                shutdown=shutdown,
                on_ready=ready,
            )
            config = uvicorn.Config(
                app,
                host="127.0.0.1",
                port=settings.port,
                workers=1,
                proxy_headers=False,
                access_log=False,
                server_header=False,
                timeout_keep_alive=5,
                timeout_graceful_shutdown=5,
                limit_concurrency=64,
                h11_max_incomplete_event_size=16384,
            )
            server = uvicorn.Server(config)
            server.run(sockets=[listener])
            if not server.started:
                raise ServiceError("STARTUP_FAILED", "The local service could not start.")
        finally:
            listener.close()


def connect(args) -> tuple[LocalClient, str | None]:
    initial = Settings(args.data_dir, port=args.port or 8765)
    runtime = read_runtime(initial) if initial.runtime_file.exists() else None
    port = args.port if args.port is not None else runtime["port"] if runtime else 8765
    settings = Settings(args.data_dir, port=port)
    client = LocalClient(settings)
    client.health()
    if not getattr(args, "public", False):
        client = LocalClient(settings, read_token(settings.token_file))
        status = client.request("GET", "/api/v1/status")
        if type(status.get("api_version")) is not int or status["api_version"] != 1:
            raise ServiceError(
                "API_VERSION_UNSUPPORTED", "The service API version is incompatible with this CLI."
            )
        if (
            runtime
            and runtime["port"] == port
            and status.get("instance_id") != runtime["instance_id"]
        ):
            raise ServiceError(
                "INSTANCE_CHANGED",
                "Service discovery does not match the running instance. Check its data directory.",
            )
    return client, runtime["instance_id"] if runtime and runtime["port"] == port else None


def stop(client: LocalClient, instance_id: str | None) -> dict:
    client.request("POST", "/api/v1/service/stop")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            status = client.request("GET", "/api/v1/status")
            if instance_id and status.get("instance_id") != instance_id:
                return {"status": "stopped"}
        except ServiceError as exc:
            if exc.code == "SERVICE_UNAVAILABLE":
                return {"status": "stopped"}
            raise
        time.sleep(0.1)
    raise ServiceError(
        "SHUTDOWN_TIMEOUT", "Shutdown was requested but the service has not exited yet."
    )


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="Start and inspect the local CodeTrace backend")
    result.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__} (API {API_VERSION})"
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", type=Path, default=default_data_dir())
    common.add_argument("--port", type=int, default=os.environ.get("CODETRACE_PORT"))
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("start", parents=[common], help="Start in the foreground on 127.0.0.1")
    health = commands.add_parser("health", parents=[common], help="Check the running service")
    health.add_argument(
        "--public", action="store_true", help="Only request minimal unauthenticated readiness"
    )
    commands.add_parser("stop", parents=[common], help="Request authenticated graceful shutdown")
    commands.add_parser("schema", parents=[common], help="Print the authenticated OpenAPI contract")
    commands.add_parser(
        "backup", parents=[common], help="Back up the database while this service is stopped"
    )
    add_commands(commands, common)
    add_review_commands(commands, common)
    add_index_commands(commands, common)
    add_provenance_commands(commands, common)
    add_evaluation_commands(commands, common)
    return result


def main() -> None:
    args = parser().parse_args()
    try:
        if args.command == "evaluations" and args.evaluation_action in OFFLINE_ACTIONS:
            payload, code = execute_evaluation(args)
            print(json.dumps(payload, indent=2, allow_nan=False))
            if code:
                raise SystemExit(code)
            return
        if args.command == "start":
            start(Settings(args.data_dir, port=args.port if args.port is not None else 8765))
            return
        if args.command == "backup":
            settings = Settings(args.data_dir, port=args.port if args.port is not None else 8765)
            if not settings.database_file.exists():
                raise ServiceError(
                    "DATABASE_UNAVAILABLE", "Start the service once before backing up its database."
                )
            with service_instance(settings):
                destination = Database(settings.database_file).backup()
            print(json.dumps({"backup": str(destination)}, indent=2))
            return
        client, instance_id = connect(args)
        if args.command == "health":
            payload = client.health() if args.public else client.request("GET", "/api/v1/status")
        elif args.command == "stop":
            payload = stop(client, instance_id)
        elif args.command == "repositories":
            payload = execute(client, args)
        elif args.command in {"reviews", "jobs", "history"}:
            payload = execute_review(client, args)
        elif args.command == "provenance":
            payload = execute_provenance(client, args)
        elif args.command == "index":
            payload = execute_index(client, args)
        elif args.command == "evaluations":
            payload = execute_remote_evaluation(client, args)
        else:
            payload = client.request("GET", "/api/v1/schema")
        print(json.dumps(payload, indent=2))
        if (
            args.command == "jobs"
            and args.job_action == "wait"
            or args.command == "index"
            and args.index_action == "wait"
            or args.command == "evaluations"
            and args.evaluation_action == "wait"
        ) and payload["status"] != "completed":
            raise SystemExit(2)
    except ServiceError as exc:
        print(f"{exc.code}: {exc.message}", file=sys.stderr)
        raise SystemExit(1) from None
    except (OSError, ValueError):
        print(
            "LOCAL_STATE_ERROR: Check the service data directory and file permissions.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
