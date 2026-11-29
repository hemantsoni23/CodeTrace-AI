# Checkpoint 4C: review history, feedback, and retention

Stage 4 is complete: both clients can inspect persisted review history, record explicit finding usefulness, delete finished runs, and configure automatic retention. Backend 0.6.0/API 1/schema 3, dashboard 0.3.0, extension 0.4.0. Optional model integration starts at checkpoint 5A.

## Upgrade and run

Stop your existing service before setup, preserving its data directory. Upgrading schema 1 or 2 makes a private pre-migration backup; job/finding IDs, registrations and prior results are preserved. Retention starts disabled. Do not replace the database to upgrade.

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage4c-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage4c
```

Use a new demo directory or choose another name. Keep that service terminal open and use its printed address/token-file path. Use another `--port` if a service you want to keep is already on 8765.

Connect at `http://127.0.0.1:8765/`, explicitly register the demo, and start an unstaged review. Expect one PY001 warning at `quantities.py:4–5`; this remains a heuristic, not proof of a bug. Use **Reviews** for the checks below. Install the extension through its development host or package it with `npm --prefix extension run package`, then **Install from VSIX** using `extension/codetrace-local-review-0.4.0.vsix`.

## Check the new features

| Workflow | Expected outcome |
| --- | --- |
| Dashboard history filters | Combine status, scope, and created-from/before. Dates use the browser's local timezone; requests carry UTC timestamps. Repository selection supplies the repository filter. |
| More than 20 matching runs | Next/Previous pages, newest first; Refresh retrieves current rows/counts. Concurrent changes can shift offset pages. |
| Finding feedback | Select Useful, Not useful, or Unresolved. It is persisted separately from the unchanged original review result. Not rated means no feedback row. |
| Reopen/reload/restart | The explicit rating and original IDs/results persist. Restart requires a new browser sign-in and editor reconnect. |
| Change feedback from VS Code | Run **CodeTrace: Rate Finding** after opening that review. **Refresh selected review** in the browser loads the latest rating. Last successful write wins; no live collaboration stream. |
| Delete selected review | Expand **History storage and retention**. The dialog names its target; Cancel preserves it. Confirm removes the finished job, findings, feedback and submission key. |
| Delete pending review | Disabled in the dashboard; API/editor reject with JOB_ACTIVE. Cancel it and wait for a terminal state first. |
| Clear repository/all finished history | The confirmation explicitly names repository/global scope. Pending jobs, registrations, source/Git files and independent backups remain. List filters do not narrow bulk deletion. |
| Global retention | Blank age/count fields disable each limit. Save requires confirmation; enabling limits authorises automatic deletion across all repositories. |
| Prune using saved policy | Explicit confirmation applies the saved global policy immediately and reports deleted/preserved counts. |

Feedback records only a rating and update timestamp; no free-text/source comment is collected. It is a user usefulness signal, not evaluation ground truth or an authorship label. Source attribution remains unknown.

VS Code's Reviews title menu also provides **Filter Review History**, **Next/Previous Review History Page**, **Delete Selected Review**, **Clear Finished Review History**, and **Configure Global Review Retention**. Filter dates accept ISO timestamps with a timezone; blank removes a bound. An opened run stays pinned even outside the current page/filter. Refresh/open synchronises metadata and ratings. History controls require backend 0.6.0; the editor still needs its exact trusted registered workspace to be available.

## Retained data and deletion

SQLite retains requests/settings, repository-relative paths, hashes, job state/timestamps, safe errors, static findings/locations, skips/limitations/counts, retry relationships, hashed submission keys, ratings, and retention settings. PY001 findings do not quote source. No full source, diff, prompt, transcript, credential value or raw exception is added to history.

Deleting a job cascades findings/feedback and releases its submission key. Retrying a deleted parent is unavailable; surviving children keep their IDs/results with `retry_of: null`. Resubmission with a deleted key can create a new run. Deletion cannot be undone through CodeTrace. Independent database backups and already opened browser/editor documents may retain older data; deletion is not a forensic-erasure guarantee.

Retention is global and opt-in: `max_age_days` 1–3650 and/or `max_terminal_jobs` 1–1000, with null disabling a limit. It deletes the union of terminal runs older than the finish-time cutoff and runs beyond the newest count. Ordering falls back to creation time and uses creation time/ID to break ties. Only queued/running jobs are protected; completed, failed, cancelled and interrupted runs are eligible.

The worker prunes at startup and about every minute between jobs. Long work can delay maintenance; a stopped service does nothing. The existing 1,000-total-job hard cap remains, so choose a finished-job count below 1,000 to leave submission headroom. Disabled retention preserves history and returns JOB_LIMIT at capacity rather than silently overwriting it. Disabling retention cannot restore deleted records.

## CLI equivalents

Use UUIDs returned by your demo service:

```sh
repo_id='<repository UUID>'
job_id='<job UUID>'
finding_id='<finding UUID>'
backend/.venv/bin/codetrace-server jobs list --repository-id "$repo_id" --status completed --scope unstaged --limit 20 --offset 0 --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server jobs feedback "$job_id" "$finding_id" --rating useful --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server jobs show-feedback "$job_id" --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history retention --data-dir /tmp/codetrace-stage4c
```

Destructive examples apply only to the disposable demo; `--yes` is required:

```sh
backend/.venv/bin/codetrace-server jobs delete "$job_id" --yes --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history configure --max-age-days 30 --max-terminal-jobs 100 --yes --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history prune --yes --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history clear --repository-id "$repo_id" --yes --data-dir /tmp/codetrace-stage4c
```

Omit `--repository-id` on clear to remove finished history globally. `history configure --yes` with no limits disables both limits. All commands call the running local service through its private credential/discovery flow.

## Verification and checkpoint

Use the existing [4B verification commands](stage-4b.md#verification), plus the backend suite:

```sh
backend/.venv/bin/ruff check backend
backend/.venv/bin/ruff format --check backend
backend/.venv/bin/python -m unittest discover -s backend/tests
```

Coverage includes schema-2 upgrade/backup preservation, feedback membership/upsert/restart, API authentication/CSRF, filter/timezone/range validation, deletion cascades/races, running/queued protection, retry detachment/key expiry, startup/periodic retention, CLI confirmation, 21-run browser pagination, real feedback/delete/retention controls, and actual backend/editor parity after restart. See [status](status.md) for the checks actually run and [API reference](api.md) for all 27 operations.

Stop here for owner testing/push. Suggested commit: `feat: add review history feedback and retention controls`. Next: **5A**, optional local-model provider contract and integration. No model, index, provenance adapter or evaluation is included in Stage 4.
