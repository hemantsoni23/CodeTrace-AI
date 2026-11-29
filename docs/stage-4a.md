# Checkpoint 4A: persistent deterministic reviews

The backend/CLI can now review saved Python changes in a background job and persist validated findings. The first rule, **PY001**, warns about a newly introduced bare `except: pass` on changed after-side lines. No model is used. Dashboard/editor review controls arrive in 4B; their existing change-inspection workflows continue to work.

Backend version is **0.5.0**, HTTP API version remains **1**, and database schema is **2**. Stop an older service before updating. Startup automatically creates a private pre-migration backup before upgrading schema 1; registrations and the token are preserved. Browser sessions require sign-in again.

## Run the review demo

From the project root, in terminal one:

```sh
sh scripts/setup-backend.sh
python3 scripts/create-demo.py /tmp/codetrace-stage4a-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage4a
```

Choose a new demo path if it already exists; the helper never overwrites one. If port 8765 is occupied, reuse your explicitly upgraded service or start this one with another `--port`. All CLI commands must use that service's data directory. Keep terminal one open.

In terminal two, from the same project root:

```sh
repo_id=$(backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage4a-demo --trust --name ReviewDemo --data-dir /tmp/codetrace-stage4a | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

job_id=$(backend/.venv/bin/codetrace-server reviews start "$repo_id" --scope unstaged --idempotency-key demo-review-001 --data-dir /tmp/codetrace-stage4a | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

backend/.venv/bin/codetrace-server jobs wait "$job_id" --data-dir /tmp/codetrace-stage4a
```

Expected: `status` is `completed`; `result.findings` contains a **PY001 warning in `quantities.py`, after-side lines 4–5**. It includes a stable persisted finding ID, snapshot hash, validated location, explanation, suggested action, and `source_attribution: "unknown"`. The evidence text describes the AST pattern; it contains no copied source excerpt. A warning is a review suggestion, not proof of a bug.

The demo still includes staged/unstaged `orders.py` and an opt-in untracked helper. Reviewing `staged` instead sees the original `quantities.py`, with no PY001 finding:

```sh
backend/.venv/bin/codetrace-server reviews start "$repo_id" --scope staged --data-dir /tmp/codetrace-stage4a
backend/.venv/bin/codetrace-server jobs list --repository-id "$repo_id" --data-dir /tmp/codetrace-stage4a
```

Use the returned job ID with `jobs wait` or `jobs show`. Untracked review requires explicit repeated `--path`, for example `reviews start "$repo_id" --scope untracked --path 'new helper.py'`. API/CLI parameters accept no arbitrary unregistered repository paths.

## Check lifecycle behaviour

| Action | Expected result |
| --- | --- |
| Repeat the original `reviews start` with the same idempotency key/body | Return the original job ID; do not review new disk content silently. |
| Reuse that key with another scope/body | `IDEMPOTENCY_CONFLICT`; choose a new key for a new review. |
| Show or list jobs | Persisted metadata/status/timestamps; detailed `show` includes completed results. List responses omit results. |
| `jobs cancel JOB_ID` | Queued work cancels immediately. Running work records a cooperative request; terminal cancellation is an idempotent no-op. |
| `jobs retry JOB_ID` | Only failed/cancelled/interrupted parents are retryable. Create a new ID with `retry_of` and capture fresh saved inputs for the original scope/paths. |
| Save edits after queueing, before collection | The worker rejects the changed fingerprint with `SNAPSHOT_CHANGED`; no partial findings are retained. |
| Change inputs during analysis | Completed findings stay bound to the analyzed snapshot; `stale_at_completion` reports the final recheck or remains null if recheck was unavailable. |
| Review invalid Python, skipped content, or deleted-only changes | Per-file reasons and limits are visible. If nothing was checked, the summary explicitly says no checks ran. |
| Restart after completion | The same job/finding IDs and results remain. |
| Restart with queued/running state | Queued jobs resume with fingerprint preconditions. Running jobs become interrupted; a persisted user cancellation becomes cancelled. No running job is silently rerun. |
| Remove a registration | Its jobs/findings and matching selection are removed; repository files remain. Backups can retain older metadata. |

Most demo reviews finish quickly, so a manual cancellation may find an already completed job. Deterministic tests use barriers to verify running cancellation and shutdown races without introducing a production delay setting.

`jobs wait` polls for at most 30 seconds by default; `--timeout` accepts values greater than 0 and at most 300. Exit codes: **0** for completed, **2** for another terminal status, **1** for an API/service failure or wait timeout. A wait timeout does not cancel the job. A completed job means execution finished; inspect `checks_run`, skips, limitations, and findings before interpreting its result.

```sh
backend/.venv/bin/codetrace-server jobs show "$job_id" --data-dir /tmp/codetrace-stage4a
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage4a
```

To check restart persistence, start terminal one's service again, then repeat `jobs show`. Graceful stop interrupts active work at a cooperative boundary, preserves queued work, and can wait for an in-flight bounded Git command. The CLI waits up to 30 seconds for service shutdown.

## Scope and storage

- PY001 compares parsed before/after code, checks changed after-side lines, and conservatively counts existing matching handlers within enclosing named scopes. Moves, scope renames, and replacements can still be missed or misclassified. No accuracy claim is made.
- Source parsing never executes repository code. AST traversal is capped at 50,000 nodes per side, findings at 100 per job, pending jobs at 100, and retained jobs at 1,000. Existing repository file/context limits still apply. AST traversal limits are checked after parsing; this is not process-level resource isolation.
- Only one review worker runs across repositories. Reader access remains serialized with ordinary inspection; transient `BUSY` failures require explicit retry.
- SQLite stores job requests/settings/fingerprints, status/stage/timestamps, safe errors, skips/limitations/counts, and static finding text/locations. It stores no full source, diffs, prompts, transcripts, token values, or raw exception text.
- Results describe their analyzed snapshot. `stale_at_completion: false` describes the finish-time recheck, not a promise that files have remained unchanged since then. Fetch current change metadata to compare fingerprints later.
- Reviews continue independently of client connections. Idempotency records live with their jobs and disappear when that registration/history is removed. Full history/retention/per-run deletion controls belong to 4C; removal currently happens at the registration level.

## Verification and next checkpoint

```sh
backend/.venv/bin/ruff check backend scripts/create-demo.py
backend/.venv/bin/ruff format --check backend scripts/create-demo.py
backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=engine/src backend/.venv/bin/python -m unittest discover -s engine/tests -v
npm --prefix dashboard run api:check
```

See [status](status.md) for the actual checks run and [API reference](api.md) for all five new operations. Existing dashboard/extension suites remain regression checks. No model, provenance, index, or review UI is claimed by 4A.

Suggested commit: `feat: add persistent review jobs and deterministic Python check`.

Next is **4B**, review controls/progress and finding views in the dashboard and extension, after owner testing and checkpointing.
