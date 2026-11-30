# Checkpoint 6A: incremental Python indexing

Backend **0.8.0/API 1/schema 5** and dashboard **0.5.0** add explicit saved-file index jobs and a dashboard Index page. The compatible extension remains **0.5.0**. Functions/classes/imports and candidate call names are available as bounded metadata. Review providers and evidence behaviour are unchanged; using the index to supply review context is 6B.

## Upgrade and start

Stop your old CodeTrace service before upgrading. Preserve its private data directory if you want existing history; schema 5 adds tables and creates a private pre-upgrade backup. It does not rebuild review tables or change stored results. The [database guide](database.md) covers recovery.

From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
python3 scripts/create-demo.py /tmp/codetrace-stage6a-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage6a
```

Choose a new demo directory; the helper refuses an existing path. No Ollama/model is needed for this checkpoint. Your separately installed Ollama is not changed, started or stopped by these commands.

Open the printed backend address, normally `http://127.0.0.1:8765/`. Connect with its private token and register `/tmp/codetrace-stage6a-demo` with explicit trust. The demo has two tracked Python files, plus a separately untracked helper.

## Dashboard walkthrough

1. Select **Index → Refresh Python index**. A durable queued job progresses through scanning, parsing and validating, sharing one worker with reviews. Closing the page does not cancel it.
2. Expect **2 stored files · 2 parsed · 0 reused · 2 symbols**. Open `orders.py` or `quantities.py` to inspect named definitions, imports, candidate calls and ranges. Source text is not stored in the index.
3. Refresh again without edits. Expect **0 parsed · 2 reused**. The backend still reads/hashes bounded saved files and rechecks them before publishing; it avoids parsing unchanged content.
4. Edit and save one tracked function, then refresh. That file is parsed again; the other is reused. The displayed generation is historical until another explicit refresh. Indexing does not include unsaved editor buffers or the staged copy of a file.
5. Introduce invalid Python in one demo file and refresh. The generation is marked partial, the file shows a parse limitation and its old definitions are removed. Review still works independently; deterministic parse/no-checks disclosures remain in place.
6. Select **Clear index data**, cancel once, then confirm if you want to test deletion. It removes this repository's index metadata and finished index jobs. Reviews, repository files and Git state remain. Cancel/wait for pending indexing before clearing. Backups can retain older metadata.

The dashboard uses the default limits and indexes tracked saved Python files. The CLI/API below support custom bounds and explicit untracked selections. The extension continues to use shared review/inspection APIs; index search/navigation is not added to it in 6A.

```mermaid
sequenceDiagram
    participant Client as Dashboard or CLI
    participant API as Shared local backend
    participant Worker as One FIFO worker
    participant Files as Allowed saved Python files
    participant DB as Private SQLite metadata
    Client->>API: Explicit index request and optional idempotency key
    API->>DB: Persist queued index options
    API-->>Client: Index job UUID
    Worker->>DB: Claim oldest review or index job
    Worker->>Files: Read bounded tracked and selected untracked files
    Worker->>DB: Look up content hashes and extractor version
    Worker->>Worker: Reuse unchanged metadata, parse changed files
    Worker->>Files: Recheck manifest, hashes and root identity
    alt Completed and not cancelled
        Worker->>DB: Atomically update changed rows and publish generation
    else Failed, cancelled or interrupted
        Worker->>DB: Persist safe job state, keep previous generation
    end
    Client->>API: Poll status and inspect generation metadata
```

## CLI walkthrough

Register through the CLI instead if the demo is not already registered:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage6a-demo --trust --name IndexDemo --data-dir /tmp/codetrace-stage6a
repo_id='<returned repository UUID>'
backend/.venv/bin/codetrace-server index start "$repo_id" --idempotency-key index-demo-001 --data-dir /tmp/codetrace-stage6a
job_id='<returned index job UUID>'
backend/.venv/bin/codetrace-server index wait "$job_id" --timeout 90 --data-dir /tmp/codetrace-stage6a
backend/.venv/bin/codetrace-server index status "$repo_id" --data-dir /tmp/codetrace-stage6a
backend/.venv/bin/codetrace-server index files "$repo_id" --limit 20 --offset 0 --data-dir /tmp/codetrace-stage6a
backend/.venv/bin/codetrace-server index file "$repo_id" orders.py --data-dir /tmp/codetrace-stage6a
```

If registered through the browser, use its repository UUID rather than registering the same canonical root again. Index job UUIDs belong to `index show/wait/cancel/retry`, not review `jobs` commands.

A fresh key starts a refresh; reusing the same key/body reopens the original job. Include the untracked helper explicitly if wanted:

```sh
backend/.venv/bin/codetrace-server index start "$repo_id" --untracked-path 'new helper.py' --max-files 1000 --max-file-bytes 524288 --max-total-bytes 16777216 --deadline 60 --data-dir /tmp/codetrace-stage6a
```

Each generation covers tracked candidates plus only the untracked files selected for that refresh. A later tracked-only refresh removes prior untracked metadata. Select 1–20 non-ignored, relative Python paths; no implicit untracked inclusion occurs. File and byte limits are independent from review-snapshot collection limits, while registration exclusions still apply.

```sh
backend/.venv/bin/codetrace-server index show "$job_id" --data-dir /tmp/codetrace-stage6a
backend/.venv/bin/codetrace-server index cancel "$job_id" --data-dir /tmp/codetrace-stage6a
backend/.venv/bin/codetrace-server index retry "$job_id" --idempotency-key index-retry-001 --data-dir /tmp/codetrace-stage6a
backend/.venv/bin/codetrace-server index clear "$repo_id" --yes --data-dir /tmp/codetrace-stage6a
```

Retry is only for failed/cancelled/interrupted jobs. It creates a linked job preserving options, with current saved inputs. Completed jobs need a new refresh instead. `index wait` exits 0 for completed, 2 for another terminal state and 1 for a CLI/API error or wait timeout. A wait timeout does not cancel work.

## Bounds, data and recovery

| Bound | Default / maximum |
| --- | --- |
| Tracked manifest | At most 10,000 unique tracked paths; Git output is also bounded to 4 MiB. |
| Python files selected | 1,000 / 5,000; sorted path order, omitted count disclosed. |
| File bytes | 512 KiB / 2 MiB; minimum 1 KiB. |
| Total source bytes | 16 MiB / 64 MiB; minimum 1 KiB. Source is read again during validation. |
| Deadline | 60 / 120 seconds; minimum 5; cooperative checks between bounded reads/AST visits/Git calls. |
| Retained extraction per file | 500 definitions, 500 imports, 1,000 call candidates; identifier fields up to 256 characters. Truncation is visible. |
| AST visits / generation metadata | 100,000 nodes per file / 8 MiB encoded metadata. |
| Shared queue/storage | At most 100 pending and 1,000 total review + index jobs; one active worker. |

Oversized/non-UTF-8/binary/conflicted/symbolic/unavailable files receive skip metadata and no old symbols. A tracked file deleted only from disk can remain listed as skipped until removed from Git's tracked paths. A rename is remove/add. Excluded/generated paths and unsupported UTF-8 Python filenames are omitted and counted in excluded_paths before reading; no model, repository code, hooks or Git configuration is executed/modified by indexing.

Parsing is bounded but cooperative; an individual parse or filesystem/Git operation is not preempted immediately. Named definition ranges are syntactic, and call candidates do not resolve imports, aliases, inheritance, dynamic behaviour or runtime dependency edges. UTF-8 source/filenames and the backend's Python grammar are supported. See the [decision](decisions/0008-incremental-python-index.md).

Failure, changed inputs, cancellation or shutdown preserve the last completed generation. Publication and job completion share one transaction. On restart, running jobs become interrupted (or cancelled when requested); queued jobs resume against current saved inputs. The previous index remains historical, with freshness `not_checked`. No background watcher is installed.

Index metadata includes relative paths, hashes, symbol/import/call names, ranges, bounds and job progress/errors. It excludes full source, literals, docstrings, comments, prompts and full ASTs. Metadata can still be sensitive. Review retention deletes only review history; index clear is separate. Removing a registration cascades its index metadata/jobs, without deleting source or Git. Independent backups remain separate.

## Verification and checkpoint

Run the suites without a model:

```sh
backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix dashboard test
npm --prefix dashboard run api:check
npm --prefix dashboard run build
npm --prefix dashboard run test:e2e
npm --prefix extension run test:integration
```

The [status page](status.md) records actual local results, including incremental edit/delete/rename behaviour, exclusions, bounds, path-swap protection, cancellation/shutdown/restart, atomic failure preservation, shared FIFO/capacity, schema-4 upgrade/backup preservation and CLI/browser workflows.

Stop here for owner testing/push. **6B** adds lexical/symbol search and freshness-checked AST/related context for reviews. Suggested commit: `feat: add bounded incremental Python index jobs and dashboard`.
