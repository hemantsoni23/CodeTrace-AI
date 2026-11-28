# Stage 2B: repositories and persisted registration

This checkpoint adds a private migrated SQLite registry, explicit repository trust, multiple registrations/selection, scoped change/diff APIs, CLI commands, and metadata backup. The dashboard and editor HTTP migration are later checkpoints; the current VS Code inspector still runs independently.

## Start with a synthetic repository

Stop a previously running backend before upgrading, then run from the project root:

```sh
sh scripts/setup-backend.sh
python3 scripts/create-demo.py /tmp/codetrace-stage2b-demo
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage2b
```

The demo refuses to overwrite an existing directory. Use another path consistently if needed. It stages an original `orders.py`, leaves a modified saved version, and adds an untracked helper; no commit is made. The backend creates its registry in the separate private data directory.

In a second terminal, register that root explicitly:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage2b-demo --trust --name Demo --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories list --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories active --data-dir /tmp/codetrace-stage2b
```

Registration returns a UUID. Set a shell variable to that returned value:

```sh
repo_id='<returned UUID>'
backend/.venv/bin/codetrace-server repositories show "$repo_id" --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories changes "$repo_id" --scope unstaged --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories diff "$repo_id" --scope staged --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories diff "$repo_id" --scope unstaged --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories diff "$repo_id" --scope untracked --path 'new helper.py' --data-dir /tmp/codetrace-stage2b
```

Expected results:

| Action | Expected result |
| --- | --- |
| Register without `--trust` | CLI refuses; API also requires strict `trusted: true`. |
| Register the same root again | `REPOSITORY_ALREADY_REGISTERED`. |
| Show registration | Canonical root, display/config metadata, current branch/HEAD; HEAD is null in this no-commit demo. |
| List unstaged changes | Metadata/fingerprint only; no before/after source. |
| Inspect staged diff | Empty before side, original two-argument `total` function after. |
| Inspect unstaged diff | Index baseline before; saved `discount` argument and subtraction after. |
| Inspect untracked helper | Included only when selected; safe handling of the space in its filename. |
| Inspect untracked without paths | `INVALID_SELECTION`. |

For a second synthetic repository, repeat the demo script with another directory, register it, then use `repositories select <second UUID>`. `repositories select --clear` clears the selection. All commands accept `--data-dir`; put those common options after the repository action. Explicit ID-based diff requests continue to target that ID regardless of the global active selection.

Registration options include repeated `--exclude`, `--max-files`, `--max-file-bytes`, `--max-context-bytes`, and `--make-active`. Their defaults/bounds and exact HTTP request/response bodies are in the [API reference](api.md). Configuration is currently fixed at registration; re-register explicitly to change it.

## Restart, stale snapshot, backup, and removal

1. Stop and restart with the same data directory. List/active selection should survive with the same repository ID. A new browser session is required.
2. Save the `snapshot_hash` from a changes response, edit/save the real demo file, and call `repositories diff <id> --snapshot-hash <old hash>`. Expect `SNAPSHOT_CHANGED`; omit the old precondition or refresh to inspect the new snapshot.
3. Stop the service and run `codetrace-server backup --data-dir /tmp/codetrace-stage2b` through the project-local executable. It should print a private backup path. Running backup while the service owns that directory should fail.
4. Restart, then run `repositories remove <id>`. List/active should clear that registration, and the demo's `.git`, saved files, and index should still exist unchanged. Repeated removal returns `REPOSITORY_NOT_FOUND`.

The root/Git metadata identity is checked before inspection. Moving/deleting/replacing a registered directory produces an actionable error while retaining its registration so you can remove it. Source symlinks, exclusions, binary/unsupported content, and resource limits produce visible skips. The API never runs repository code or tests.

## Verify automatically

```sh
backend/.venv/bin/ruff check backend
backend/.venv/bin/ruff format --check backend
backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix extension test
```

Backend tests use disposable databases, loopback servers, and synthetic Git repositories; they never commit or push. Coverage includes explicit trust and authentication, scope correctness, persistence, safe removal, replacement/symlink/traversal rejection, response bounds, client cancellation, migrations, and backup recovery. History-based rename/detached-HEAD fixtures remain a later gap; raw rename metadata and non-UTF-8 display handling have synthetic checks.

Suggested commit: `feat: add persisted repository registry and change API`.

Next checkpoint: **3A**, the same-origin dashboard repository/change workflow.
