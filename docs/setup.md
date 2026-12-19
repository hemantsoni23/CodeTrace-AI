# Setup

Current release: **backend/dashboard/extension 1.0.0, API 1, schema 9**, engine library 0.1.0. Use the [short demo](demo.md) or [prebuilt bundle instructions](install-bundle.md). Historical feature sections below record when capabilities were introduced.

Development requires Python 3.11+, Git, Node.js 22.12+ (22 LTS recommended), and VS Code 1.95+ for the extension. Initial verification targets macOS. Remote and virtual workspaces are unsupported.

The backend serves the built dashboard and HTTP API. The VS Code extension and CLI connect to this same explicitly started service. The editor does not own its lifecycle.

## Backend and CLI

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run `sh scripts/setup-backend.sh`. This installs the exact runtime/development dependencies from `backend/uv.lock` into `backend/.venv`. It does not install a model or read a repository. Set `PYTHON` when a specific Python 3.11+ executable is needed. The setup script fails if uv/Python is missing rather than installing tools automatically.

Start with `backend/.venv/bin/codetrace-server start`; this runs in the foreground. Use the `health`, `schema`, and `stop` subcommands from another terminal. They discover the service port and read its token from the same data directory. Use `--port` to override the port and `--data-dir` to select private local state. `CODETRACE_PORT` and `CODETRACE_DATA_DIR` provide optional defaults; explicit flags take precedence. No remote host option is exposed.

Defaults: port `8765`; on macOS, `~/Library/Application Support/CodeTrace`; on other supported POSIX systems, `$XDG_STATE_HOME/codetrace` or `~/.local/state/codetrace`. The directory must be user-owned with mode 0700; an existing directory with broader permissions is rejected, not silently changed. `access.token`, `service.json`, `service.lock`, `codetrace.sqlite3`, and backup files are private 0600 files.

The first successful start creates a token and initialises the private SQLite database before readiness. Discovery metadata identifies the running port/instance, not an authentication secret. Reusing a data directory starts with the same token and fresh browser sessions, while registrations/selection and completed review jobs/findings persist. `stop` requests authenticated shutdown and never signals a stored PID. A crash releases the operating-system lock; explicit restart replaces stale discovery. Conflicts and unavailable services produce actionable CLI error codes.

The [2A walkthrough](stage-2a.md) covers lifecycle/authentication; the [2B walkthrough](stage-2b.md) covers registering, inspecting, switching, backing up, and removing repositories. The [API reference](api.md) documents all implemented requests and responses, including the dashboard cookie/CSRF flow.

The backend depends on the existing `engine/` package through a locked editable path dependency. Keep both directories in their repository layout and use the documented uv setup; installing only `backend/` with a generic package installer will not resolve that local source automatically. The extension packages no Python code; only the backend imports this Git/snapshot library. The former stdio launcher and CLI have been removed.

For an existing data directory, stop the previous process before upgrading, make an offline backup, rerun setup, and restart. Backend 1.0.0 uses schema 9; an existing 0.17.0/schema-9 database needs no migration. Supported schema-1–8 databases receive a private pre-migration backup before pending additive migrations; the access token is preserved. An unrecognised/corrupt/newer database fails startup visibly. Use the offline `backup` command and documented [database recovery](database.md), not manual state deletion as an upgrade strategy.

## Dashboard

After backend setup, run `sh scripts/setup-dashboard.sh`. It installs the locked browser dependencies, checks generated API types against the backend schema, and builds assets into `backend/src/codetrace_backend/dashboard_dist/`. This generated directory is ignored. A fresh checkout must build it; without it, `/` returns an actionable 503 while the API/CLI remain usable.

Start the backend explicitly and open its exact printed `http://127.0.0.1:<port>/` address. Open the private `access.token` file locally and paste its contents into the connection form. The dashboard never stores the token or CSRF secret in browser storage. Use the [3A walkthrough](stage-3a.md) for registration, diff, stale-snapshot, and removal checks.

For frontend editing, run `npm --prefix dashboard run watch` alongside the backend, then refresh the browser after each rebuild. There is no second browser-facing development server or CORS exception. Both clients share `contracts/api.d.ts`. After a backend contract change, run `npm --prefix dashboard run api:generate`, review the generated type diff, then rebuild. CI checks contract drift.

For browser tests, run `npm --prefix dashboard exec -- playwright install chromium`, then `npm --prefix dashboard run test:e2e`. The harness owns a disposable backend and synthetic repositories; do not point it at a normal service or repository. Its default port is 8899, configurable with `CODETRACE_E2E_PORT`. Generated reports and builds are ignored.

### Browser test startup

Playwright waits up to 120 seconds for the disposable backend's `/api/v1/health` response. It does not reuse an existing service or replace readiness checks with a sleep. Python output is unbuffered; fixture imports, Git setup, synthetic runtime and database/worker startup are logged. Git setup uses isolated process configuration and a 15-second command timeout; no global Git files are changed. If initialization stalls for 90 seconds, Python prints its thread stacks before the overall startup deadline.

From the project root, reproduce CI diagnostics with:

```sh
CI=true DEBUG=pw:webserver npm --prefix dashboard run test:e2e
```

The dashboard CI step already enables these readiness diagnostics and has a ten-minute outer limit. A startup timeout occurs before browser tests begin. Check the last fixture phase and HTTP probe result to distinguish initialization delays, a failed process and an unavailable listener. Changing this startup allowance does not increase individual browser-test timeouts. A port collision remains an explicit error; choose another `CODETRACE_E2E_PORT` rather than reusing a normal service.

### Background review completion and failure diagnostics

The history workflow submits one reviewed change and 20 additional staged reviews for pagination. Its original pair of global queue/running assertions used Playwright's default five-second polling limit after retention was already enabled. [Run 46812908075](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/46812908075) reached a healthy server at about 36 seconds and passed nine browser tests, but this assertion expired with one job still queued. This was a batch-completion timing failure, separate from server startup and the earlier runner-capacity incident.

The test now records all 21 IDs and checks their repository-filtered statuses/error codes in one polling result, allowing up to 60 seconds for every owned review to complete successfully **before enabling retention**. Failed, cancelled, missing or still-pending jobs cannot satisfy the assertion. This bulk test has a 120-second total bound; ordinary assertions, other test timeouts, the 120-second startup gate and all product deadlines are unchanged. Before each scenario, the disposable backend's retention policy is explicitly disabled so a failed scenario cannot leave destructive settings for the next one.

When the dashboard browser step fails, CI uses the official [upload-artifact action](https://github.com/actions/upload-artifact) to retain only `trace.zip` and `error-context.md` files under dashboard/test-results for seven days. Download `dashboard-browser-failure` from that run and open its trace with `npm --prefix dashboard exec -- playwright show-trace /absolute/path/to/trace.zip`. These files concern the disposable synthetic fixtures; no production repository or model is used by this test. Uploading diagnostics does not retry or change the failed test result. A startup failure may produce no trace; the existing streamed startup logs remain the source in that case.

### GitHub Actions runner selection

All four CI jobs use the explicit standard `macos-15-intel` label, including the Python 3.11/3.13 backend/reader matrices. This preserves macOS coverage while selecting the Intel pool rather than the ARM pool behind `macos-latest`. Node/Python, Playwright and VS Code downloads still select their normal runner architecture; there is no hardcoded ARM binary override. See GitHub's [supported runner labels](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).

[Run 46669243963](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/46669243963), commit 2b06950, finished with failure because five jobs could not acquire a hosted runner after repeated attempts. Each affected check had no runner assigned and no executed steps, with a macOS ARM capacity annotation. Only engine (3.13) ran and passed. This differs from the older Playwright health-startup timeout: increasing a test/server timeout cannot fix a job that never obtains a machine.

After committing/pushing the runner-label change, check the **new** workflow run. Re-running the old commit would still use its original `macos-latest` labels. Runner availability remains managed by GitHub; a hosted Intel pass is not claimed until that new run executes. Local Apple Silicon verification is independent of the hosted Intel matrix. Review the pinned image when GitHub changes or retires supported labels.

## VS Code extension

Run `sh scripts/setup-dev.sh` to install locked extension dependencies, copy the MIT license, clean generated output, and compile TypeScript. Backend setup is separate. No Python interpreter is needed inside the extension runtime.

Start the backend, explicitly register the workspace's exact canonical Git root through the dashboard or CLI, then open that root in VS Code. Use **Run CodeTrace Demo** or **Run CodeTrace** with F5 for development. Run **CodeTrace: Open Local Review**. Multi-root windows ask which registered root to inspect; a subdirectory is not matched to its parent registration silently.

Configure these in **User Settings** (they are machine settings, not repository settings):

| Setting | Default | Purpose |
| --- | --- | --- |
| `codetrace.serviceUrl` | `http://127.0.0.1:8765` | Exact loopback HTTP origin. Other hosts, credentials, paths, and query parameters are rejected. |
| `codetrace.tokenFile` | Empty | Absolute `access.token` path. Empty uses the standard CodeTrace data directory; custom `--data-dir` services require this setting. |

The default token location is `~/Library/Application Support/CodeTrace/access.token` on macOS, or the standard XDG state path on supported POSIX systems. Explicit paths must be absolute; no shell or `~` expansion is performed. Token files must be user-owned private regular files inside a private directory. The extension never copies the token into settings, URLs, webviews, or logs.

Use **CodeTrace: Reconnect to Backend** after a service restart or settings change. A missing registration requires explicit registration in the dashboard/CLI. **CodeTrace: Open Dashboard** opens the validated service address without credentials. Exclusions and collection limits belong to backend registration settings, replacing the old extension Python Path/exclusion settings. The old Restart Engine command is retired.

The editor follows its selected workspace's repository ID and does not modify the dashboard's shared active selection. Both clients see the same fingerprint for unchanged scope inputs. Stale diffs require refresh; failures show actionable connection/permission/version/registration guidance in the view and CodeTrace output channel. The client has a 30-second request deadline and a 4 MiB response limit; redirects and environment proxy handling are not used.

Package with `npm --prefix extension run package`, then use **Install from VSIX** with `extension/codetrace-local-review-1.0.0.vsix`. The package contains only the client/license/assets, and no Python engine or credential. Closing/reconnecting the editor never stops the backend. Follow the [3B walkthrough](stage-3b.md) for manual and automated checks.

## Deterministic review CLI

After backend setup/start and explicit registration, use `codetrace-server reviews start REPOSITORY_ID --scope unstaged`, then `jobs wait JOB_ID`, `jobs show JOB_ID`, or `jobs list`. All commands use the same `--data-dir` discovery/token mechanism. `jobs cancel` is cooperative; `jobs retry` creates a linked fresh-input job for a failed/cancelled/interrupted parent. See the [4A walkthrough](stage-4a.md) for a synthetic PY001 demo and exit-code/restart checks.

The worker is part of the explicitly started backend, with one review active across repositories. No separate queue, model, account, or repository test execution is needed. Dashboard/editor review controls are available through Reviews and Start Deterministic Review; see the [4B walkthrough](stage-4b.md) for the shared job/finding demo. Registration removal now also deletes its stored jobs/findings, as disclosed by the dashboard confirmation.

For the complete browser-to-editor restart check, build the dashboard, install its Chromium dependency, and run `npm --prefix extension run test:vertical`. Both test clients and the backend use disposable local fixtures.

## History and local data

Backend 0.6.0, dashboard 0.3.0 and extension 0.4.0 add filtered/paginated history, explicit usefulness ratings, confirmed finished-run deletion, and global opt-in retention. Start with the [4C walkthrough](stage-4c.md). Upgrading preserves prior results and starts with automatic pruning disabled. Enabling age/count limits authorises deletion of finished jobs/findings/feedback across all repositories; queued/running jobs are protected. Independent backups are retained separately.

## Optional local model (Stage 5)

The locked backend now includes the existing HTTPX2 async client as a runtime dependency. A trusted Ollama-compatible runtime and an explicitly selected local GGUF model must be installed/configured separately. CodeTrace does not start/install/pull a runtime/model. The [5A walkthrough](stage-5a.md) covers local-only confirmation, readiness and CLI/API review options. The [5B walkthrough](stage-5b.md) covers your separately installed Ollama, dashboard/VS Code selection controls, testing and shutdown. Both clients default to deterministic review and require explicit model confirmation/selection. The [initial real-model sample](model-verification.md) records results and limitations. Upgrade is additive with the usual private backup and preserved history.

## Saved Python index (6A)

Backend 0.8.0 and dashboard 0.5.0 add the **Index** repository page and `codetrace-server index` commands. Indexing is explicit, bounded and independent of review/model configuration. It stores paths, hashes, names and ranges, with no full source. Follow the [6A walkthrough](stage-6a.md) for upgrade, demo, expected reuse counts, untracked opt-in, cancellation/restart and clearing. Index jobs share queue/storage capacity with reviews; review retention does not remove index jobs. The compatible extension remains 0.5.0 and keeps its existing inspection/review workflow.


## Search and review context

Backend 0.9.0/API 1/schema 6, dashboard/extension 0.6.0 add indexed filename/symbol/identifier search, checked saved-source excerpts and optional AST/related review context. After upgrading, refresh each existing Python index to populate the new identifier metadata; older filename/symbol data remains readable. Search in the dashboard Index page or **CodeTrace: Search Indexed Code**. Source checks require the returned generation and hash.

In Reviews, preview Diff only / Diff + AST / Related code without Ollama or a submitted job. AST expansion uses the selected saved snapshot and needs no index. Related mode uses an existing index, permits only currently tracked candidates and rechecks hashes. Selecting expanded context affects explicit local-model jobs; deterministic reviews remain unchanged. Native model submission prompts for context mode. CLI equivalents are `index search`, `index source`, `index context`, and `reviews start --context-mode`.

Use the [6B walkthrough](stage-6b.md) for a runnable demo, expected results, limits and model prerequisites. CodeTrace neither installs nor changes your separately installed Ollama/model. Only confirm local-only mode after disabling that runtime's cloud features and restarting it as required by its configuration.


## Snapshot source labels

Backend 0.10.0/API 1/schema 7 and dashboard/extension 0.7.0 add explicit human/AI self-report labels. In the dashboard, open **Provenance**, choose the saved scope and label a file change or available changed range. For untracked files, select 1–20 paths explicitly. Refresh before labelling edited content. **Saved labels** pages show historical metadata with confirmed removal. Review findings offer **Inspect source labels** against their original fingerprint.

VS Code commands are **Show Source Labels**, **Label Saved Change** and **Remove Source Label**. The source view can target current saved scopes or a selected review snapshot. Stale review snapshots are refused; historical label removal remains available. CLI `provenance show/label/list/delete` shares the same API and private token discovery. No model is needed.

Schema 7 adds only provenance metadata tables and preserves existing history/index state. Label and fixture-event storage is separate from review retention/index clear, capped at 500 of each per repository. Registration removal cascades them; source/Git and independent backups stay intact. No agent capture/hook/configuration is enabled. Follow the [7A walkthrough](stage-7a.md) for a model-free demo and limits.


## Codex capability inspection

Backend 0.11.0/API 1/schema 7 and dashboard/extension 0.8.0 add a dated adapter assessment and metadata-only inspection of explicitly supplied hook examples. Upgrade from 0.10.0 has no database migration. Neither Codex nor Ollama is required for these product features.

In **Provenance → Provenance adapter support**, inspect the inactive assessment and optionally load a synthetic JSON example. The inspector does not capture activity or enable hooks; raw commands/output/IDs are discarded and source attribution stays unknown. **CodeTrace: Inspect Provenance Adapter Support** opens the same assessment as a read-only native document. CLI equivalents are `provenance adapters` and `provenance codex-inspect REPOSITORY_ID --event-file FILE`, with `-` for stdin. Example inputs are bounded to 16 KiB in the UI/CLI.

The [7B.1 walkthrough](stage-7b-1.md) covers the model-free demo and [capability report](codex-capability-investigation.md) records evidence, uncertainty and the 7B.2 validation gate. No agent configuration, hook, transcript or Git-note setup is installed. The example inspector is not an executable capture hook.

## Disposable Codex validation lab

Backend **0.12.0** adds a separate experimental CLI; schema 7 and the existing clients remain compatible. After backend setup, run `backend/.venv/bin/codetrace-codex-lab prepare /tmp/codetrace-codex-lab` with a new directory. This only creates a synthetic workspace, private metadata/database and inactive proposed-hooks.json. It starts no service/agent/model and writes no active hook. Use `report --lab DIRECTORY` to inspect the empty lab or metadata from explicitly supplied test input.

Follow the [7B.2 guide](stage-7b-2.md) before considering activation. Live validation is pending a concrete owner-approved configuration and ordinary Codex review/trust. The collector watches only sample.py; it is not a production adapter, API collector or repository scanner. A normal Codex session has its own account, model and retention behavior; it is separate from CodeTrace's local review runtime. No global settings need modification for the proposed project-local experiment.

## Saved-run comparison

Backend **0.13.0** adds `codetrace-server jobs compare BASELINE_UUID CANDIDATE_UUID --data-dir DIRECTORY` and authenticated GET /api/v1/reviews/compare. Both runs must be completed, distinct and from the same repository registration. An existing schema-7 database needs no migration. Comparison reads retained results only and works with unavailable current source; deleted history cannot be compared. A model and active Codex hooks are unnecessary. Follow the [7C.1 guide](stage-7c-1.md) for the model-free demo, request/response interpretation and matching limits. Dashboard/extension **0.9.0** add comparison controls and finding filters in 7C.2. Use backend 0.13.0 or later, rerun `sh scripts/setup-dashboard.sh` and `sh scripts/setup-dev.sh`, then reload the browser and extension host (or package/install the new VSIX). No new route, migration or dependency is needed.

In **Reviews → Compare saved reviews**, enter completed baseline/candidate UUIDs or pin the selected run on each side, then **Compare reviews**. In VS Code use **Compare Saved Reviews**, **Filter Findings**, **Open Comparison Finding Evidence**, **Refresh Review Comparison** and **Clear Review Comparison**. Filters change the view only; full totals stay visible. History paging/filtering preserves pins; explicit history refresh or local deletion/retention changes clears the report, requiring another comparison. External changes are observed on explicit refresh/comparison/evidence reads. Follow the [7C.2 walkthrough](stage-7c-2.md) for both-client testing and stale/deleted evidence behavior.


## Offline fixture evaluation (8A.1)

Backend **0.14.0** adds `codetrace-server evaluations datasets`, `evaluations dataset python-review-v1` and `evaluations run python-review-v1`. Run normal backend setup; no new dependency, data-directory creation, migration or service startup is needed. Existing clients stay at 0.9.0/API 1; the HTTP API remains unchanged.

Evaluation uses only the bundled authorised synthetic corpus and fresh temporary Git indexes/worktrees. Git must be on PATH. The deterministic rule and evidence validation are the production implementations; source is never executed. The CLI defaults to development cases, with explicit `--split held_out|all`, a cooperative `--timeout 1–300` seconds (60 default), and optional `--output` for an exclusively created 0600 JSON report. A completed execution exits 0 even with issue misses/false positives; incomplete/failed/cancelled runs return 2, and setup/input/output errors return 1.

Do not pass service `--data-dir`, `--port` or model flags to these offline commands. They neither contact the API nor populate dashboard review history. Use the [8A.1 walkthrough](stage-8a-1.md) for copyable commands, expected sample outcomes and report cleanup; [evaluation protocol](evaluation.md) explains the draft labels and metric limits. Persistent evaluation datasets/jobs/runs through the service are available in 8A.2 below.


## Persistent evaluations (8A.2)

Stop the old backend before upgrading an existing data directory, run `sh scripts/setup-backend.sh`, and restart using the same directory. Backend **0.15.0/API 1/schema 8** creates a private schema-7 backup before adding evaluation dataset/job tables. Existing registrations, reviews/results/keys/feedback, retention, context/indexes and source labels are preserved. Client versions stay 0.9.0; no new model/runtime or dependency is installed.

With the service running, `evaluations catalog` reads its installed dataset metadata, `evaluations start python-review-v1` enqueues a development-split job, and `evaluations wait UUID --timeout 60` waits for its terminal status. These commands accept the normal `--data-dir`/`--port` service options and read the private token automatically. `start --split held_out|all`, `--expected-sha256`, `--timeout 1–300` and `--idempotency-key` configure explicit submissions. `list` supports dataset/status/split filters and paging. `show`/`wait --output NEWPATH` creates a private JSON job/report export without overwriting files. `cancel` is cooperative, `retry` creates a linked new run against the original dataset hash, and `delete UUID --yes` removes a terminal evaluation.

Evaluation, review and index jobs share one FIFO worker, 100 pending and 1,000 total job capacity. Review retention/index clearing/registration removal do not remove evaluations. Deleting the last job referencing a dataset version also removes its persisted manifest; the bundled corpus stays installed. Queued jobs resume after restart with pinned input checks; previously running jobs become interrupted, requiring explicit retry. The [8A.2 guide](stage-8a-2.md) has a model-free walkthrough and lifecycle/error behavior. Dashboard/model evaluation remains the next checkpoint, 8A.3.

The dashboard workflow repair for run 47139016247 waits for the requested baseline review ID and loading completion before filtering its findings. The old test could fill the previous review's filter during hash navigation, then lose that filter when the requested review mounted. Three focused repetitions and the full eleven browser workflows passed locally; existing CI diagnostics/runner settings are preserved.

## Dashboard evaluations and local-model controls (8A.3)

Update the backend and dashboard with the existing setup scripts, stop the old service, then restart using the same data directory. Backend 0.16.0 uses schema 9 and creates a private pre-upgrade backup for an existing schema-8 database. Dashboard 0.10.0 uses the `evaluation_models` capability; the extension remains 0.9.0. Existing registrations/reviews/indexes/provenance/evaluations/keys remain; browser sessions must reconnect after restart. Queued work pinned to an older evaluator fails explicitly and can be retried.

Select **Evaluations** in the sidebar; registration is unnecessary. Start with Offline PY001 and Development or All. For a short model smoke test, choose one bundled case, explicitly configure/check an installed local model and choose diff-only/AST/related context. Related mode uses a disposable index of the synthetic case. Check requested/effective context, model identity, completion and coverage before judging results. Model precision/recall stay unscored until all eligible cases receive explicit decisive judgments; a one-case result is not full-corpus accuracy.

The [8A.3 walkthrough](stage-8a-3.md) includes a model-free test, model CLI example, source inspection, judgment revision/conflict/clear behavior, export/deletion and upgrade limits. No new dependency, global runtime setting or agent hook is installed by this checkpoint. Cross-run evaluation comparison/hardening follows in 8B.

## Evaluation comparison (8B)

Run the usual backend/dashboard setup scripts, stop the old service, and restart with the same data directory. Backend 0.17.0 retains API 1/schema 9; an existing schema-9 database needs no new migration/backup. Dashboard 0.11.0 uses the evaluation_comparison capability; the extension remains 0.9.0 and existing inspection/review workflows continue to use the shared API. Completed historical reports are preserved. Old queued evaluator jobs still require explicit retry after an evaluator-version change.

Open Evaluations and pin distinct baseline/candidate runs, or use `evaluations compare BASELINE_UUID CANDIDATE_UUID`. Same dataset/labels and selected cases are required; quality deltas additionally require complete results and the same scoring method. The [8B walkthrough](stage-8b.md) includes model-free submissions/waits/comparison/export, model-context judgments, refresh/deletion behavior and measured bounds. No new dependency, installed model, registration or active hook is required. Stage 9 covers final release-readiness checks.

## Release build and removal

`sh scripts/check-project.sh --browser` runs the common local checks; `npm --prefix extension run test:vertical` adds the isolated native editor. `sh scripts/build-release.sh NEW_DIRECTORY` creates a local wheel/sdist/VSIX bundle, locked third-party constraints, installation notes and checksums. Existing destinations are refused. It does not publish. See the [release record](release.md).

The dashboard theme follows the system by default; the header can select Light or Dark. The choice lives only in mounted page memory. **Skip to main content**, visible focus and focusable comparison-table regions support keyboard use. Bundled React notices are served by the **Third-party licenses** link.

For uninstall, stop the service first, uninstall the VSIX, and remove its dedicated Python environment. State is separate: deliberately remove only the chosen CodeTrace data directory and any independent exports/backups you intend to erase. Source repositories, Git state and separately installed runtimes/models are unaffected. See [privacy](privacy.md) and the [bundle removal guide](install-bundle.md).
