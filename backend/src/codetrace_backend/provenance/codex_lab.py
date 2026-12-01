import argparse
import hashlib
import json
import os
import shlex
import sqlite3
import stat
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from ..errors import ServiceError
from ..files import open_private, read_private
from .codex import CodexHookInput, inspect_hook

MAX_INPUT = 65536
MAX_FILE = 65536
MAX_EVENTS = 100
MATCHER = r"^(apply_patch|Bash|mcp__.*)$"
MODULE = "codetrace_backend.provenance.codex_lab"


def fail(message="Use an intact, private CodeTrace lab created by prepare."):
    raise ServiceError("CODEX_LAB_INVALID", message)


def private_directory(path):
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        fail()
    return info


def write_new(path, value):
    descriptor = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(value)


def load_lab(directory):
    supplied = Path(directory).absolute()
    if supplied.is_symlink():
        fail()
    root = supplied.resolve(strict=True)
    private_directory(root)
    manifest = json.loads(read_private(root / "lab.json", 8192))
    if (
        not isinstance(manifest, dict)
        or manifest.get("format") != 1
        or manifest.get("directory") != str(root)
    ):
        fail()
    try:
        UUID(manifest["workspace_id"])
    except (KeyError, TypeError, ValueError, AttributeError):
        fail()
    info = private_directory(root / "workspace")
    if [info.st_dev, info.st_ino] != manifest.get("workspace_identity"):
        fail("The lab workspace was replaced; prepare a fresh lab.")
    return root, manifest


@contextmanager
def database(root):
    descriptor = open_private(root / "observations.sqlite3", os.O_RDWR)
    try:
        expected = os.fstat(descriptor)
        connection = sqlite3.connect(root / "observations.sqlite3", timeout=1)
        current = (root / "observations.sqlite3").lstat()
        if (expected.st_dev, expected.st_ino) != (current.st_dev, current.st_ino):
            connection.close()
            fail()
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()
    finally:
        os.close(descriptor)


def prepare(directory):
    root = Path(directory).absolute().resolve()
    temporary_roots = {Path(tempfile.gettempdir()).resolve(), Path("/tmp").resolve()}
    if not any(
        root != temporary and root.is_relative_to(temporary) for temporary in temporary_roots
    ):
        fail("Create the disposable lab below the system temporary directory.")
    if any((parent / ".git").exists() for parent in [root, *root.parents]):
        fail("Create the lab outside existing Git workspaces.")
    root.mkdir(mode=0o700)
    workspace = root / "workspace"
    workspace.mkdir(mode=0o700)
    write_new(workspace / "sample.py", "value = 1\n")
    info = workspace.stat()
    manifest = dict(
        format=1,
        directory=str(root),
        workspace_id=str(uuid4()),
        workspace_identity=[info.st_dev, info.st_ino],
        watched_file="sample.py",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    write_new(root / "lab.json", json.dumps(manifest, indent=2) + "\n")
    write_new(root / "observations.sqlite3", "")
    with database(root) as connection:
        connection.executescript("""
            CREATE TABLE observations (
                sequence INTEGER PRIMARY KEY,
                invocation TEXT NOT NULL,
                phase TEXT NOT NULL,
                payload TEXT NOT NULL,
                UNIQUE(invocation, phase)
            );
            CREATE TABLE diagnostics (code TEXT PRIMARY KEY, count INTEGER NOT NULL);
        """)
    interpreter = str(Path(sys.executable).absolute())
    command = shlex.join([interpreter, "-m", MODULE, "collect", "--lab", str(root)])
    configuration = dict(
        description="CodeTrace disposable one-file validation lab; not a production adapter",
        hooks={
            phase: [
                dict(
                    matcher=MATCHER,
                    hooks=[dict(type="command", command=command, timeout=5)],
                )
            ]
            for phase in ("PreToolUse", "PostToolUse")
        },
    )
    write_new(root / "proposed-hooks.json", json.dumps(configuration, indent=2) + "\n")
    return dict(
        directory=str(root),
        workspace=str(workspace),
        proposed_configuration=str(root / "proposed-hooks.json"),
        proposed_destination=str(workspace / ".codex" / "hooks.json"),
        active_configuration_written=False,
        capture_supported=False,
        source_attribution="unknown",
    )


def file_snapshot(workspace, expected):
    directory = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if [info.st_dev, info.st_ino] != expected:
            return dict(status="unsafe", sha256=None)
        try:
            descriptor = os.open(
                "sample.py", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
        except FileNotFoundError:
            return dict(status="missing", sha256=None)
        except OSError:
            return dict(status="unsafe", sha256=None)
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                return dict(status="unsafe", sha256=None)
            content = stream.read(MAX_FILE + 1)
            after = os.fstat(stream.fileno())
            try:
                current = os.stat("sample.py", dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                return dict(status="changed_during_read", sha256=None)

            def identity(info):
                return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

            if identity(before) != identity(after) or identity(after) != identity(current):
                return dict(status="changed_during_read", sha256=None)
        if len(content) > MAX_FILE:
            return dict(status="too_large", sha256=None)
        try:
            content.decode("utf-8")
        except UnicodeError:
            return dict(status="non_utf8", sha256=None)
        return dict(status="readable", sha256=hashlib.sha256(content).hexdigest())
    finally:
        os.close(directory)


def diagnostic(connection, code):
    connection.execute(
        "INSERT INTO diagnostics VALUES(?,1) ON CONFLICT(code) DO UPDATE SET count=count+1",
        (code,),
    )


def collect(directory, encoded):
    root, manifest = load_lab(directory)
    with database(root) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            if len(encoded) > MAX_INPUT:
                raise ValueError()
            event = CodexHookInput.model_validate(json.loads(encoded.decode("utf-8")))
        except (ValueError, UnicodeError, RecursionError):
            diagnostic(connection, "invalid_or_oversized_input")
            return
        if event.cwd != str(root / "workspace"):
            diagnostic(connection, "workspace_mismatch")
            return
        if event.tool_name not in {"apply_patch", "Bash"} and not event.tool_name.startswith(
            "mcp__"
        ):
            diagnostic(connection, "unsupported_tool")
            return
        if connection.execute("SELECT count(*) FROM observations").fetchone()[0] >= MAX_EVENTS:
            diagnostic(connection, "event_limit")
            return
        inspected = inspect_hook(manifest["workspace_id"], event)
        value = dict(
            session_id_hash=inspected.session_id_hash,
            invocation_id_hash=inspected.invocation_id_hash,
            hook_event_name=event.hook_event_name,
            tool_name=event.tool_name,
            supplied_model_name=event.model,
            has_tool_response=inspected.has_tool_response,
            observed_at=datetime.now(timezone.utc).isoformat(),
            file=file_snapshot(root / "workspace", manifest["workspace_identity"]),
        )
        try:
            connection.execute(
                "INSERT INTO observations(invocation,phase,payload) VALUES(?,?,?)",
                (inspected.invocation_id_hash, event.hook_event_name, json.dumps(value)),
            )
        except sqlite3.IntegrityError:
            diagnostic(connection, "duplicate_phase")
            diagnostic(connection, "ambiguous_" + inspected.invocation_id_hash)


def report(directory):
    root, manifest = load_lab(directory)
    with database(root) as connection:
        connection.execute("BEGIN")
        rows = [
            dict(sequence=row["sequence"], **json.loads(row["payload"]))
            for row in connection.execute("SELECT * FROM observations ORDER BY sequence")
        ]
        diagnostics = dict(connection.execute("SELECT code,count FROM diagnostics"))
    grouped = {}
    for row in rows:
        grouped.setdefault(row["invocation_id_hash"], []).append(row)
    pairs = []
    for invocation, events in grouped.items():
        pre = next((v for v in events if v["hook_event_name"] == "PreToolUse"), None)
        post = next((v for v in events if v["hook_event_name"] == "PostToolUse"), None)
        status = "incomplete"
        if pre and post:
            overlaps = any(
                other != invocation
                and any(
                    value["hook_event_name"] == "PreToolUse"
                    and value["sequence"] < post["sequence"]
                    for value in values
                )
                and not any(
                    value["hook_event_name"] == "PostToolUse"
                    and value["sequence"] < pre["sequence"]
                    for value in values
                )
                for other, values in grouped.items()
            )
            if (
                pre["sequence"] >= post["sequence"]
                or pre["tool_name"] != post["tool_name"]
                or pre["supplied_model_name"] != post["supplied_model_name"]
                or diagnostics.get("ambiguous_" + invocation)
                or overlaps
            ):
                status = "ambiguous"
            elif any(v["file"]["status"] not in {"readable", "missing"} for v in (pre, post)):
                status = "file_unavailable"
            else:
                status = (
                    "fingerprint_changed"
                    if pre["file"] != post["file"]
                    else "fingerprint_unchanged"
                )
        pairs.append(dict(invocation_id_hash=invocation, status=status, pre=pre, post=post))
    return dict(
        workspace_id=manifest["workspace_id"],
        watched_file="sample.py",
        source_attribution="unknown",
        capture_verified=False,
        capture_supported=False,
        observations=rows,
        pairs=pairs,
        current_file=file_snapshot(root / "workspace", manifest["workspace_identity"]),
        diagnostics={
            key: value for key, value in diagnostics.items() if not key.startswith("ambiguous_")
        },
        limitations=[
            "This disposable lab is not a production adapter or an event-ingestion path. Input origin and live validation cannot be established by this report.",
            "Fingerprints describe one watched file at hook boundaries. Concurrent, manual, asynchronous or unobserved edits may occur between them; no tool success, line attribution or authorship is inferred.",
            "Missing/failed/duplicate/out-of-order hooks and overlaps are incomplete or ambiguous. A post-tool response presence flag is not success.",
            "Raw inputs, commands, outputs, prompts, transcripts, source and unhashed session/turn/tool IDs are not retained. Model identity is supplied metadata only.",
        ],
    )


def main():
    parser = argparse.ArgumentParser(description="Disposable Codex hook-validation lab; no backend")
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_command = commands.add_parser("prepare", help="Create an inactive proposal outside Git")
    prepare_command.add_argument("directory", type=Path)
    for command in ("collect", "report"):
        action = commands.add_parser(command)
        action.add_argument("--lab", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "collect":
            collect(args.lab, sys.stdin.buffer.read(MAX_INPUT + 1))
        else:
            value = prepare(args.directory) if args.command == "prepare" else report(args.lab)
            print(json.dumps(value, indent=2))
    except (
        ServiceError,
        OSError,
        ValueError,
        sqlite3.Error,
        RecursionError,
        KeyError,
        TypeError,
        IndexError,
    ):
        if args.command != "collect":
            print(
                "CODEX_LAB_INVALID: Use a fresh private lab below the temporary directory.",
                file=sys.stderr,
            )
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
