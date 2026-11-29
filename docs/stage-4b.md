# Checkpoint 4B: shared review workflow

The dashboard and VS Code now submit reviews to the existing backend, show progress/cancellation, open recent persisted jobs, retry unsuccessful runs, and navigate to validated finding evidence. Dashboard 0.2.0 and extension 0.3.0 use backend 0.5.0, API 1, schema 2. No migration or new endpoint is required.

## Run the demo

From the project root, with Python 3.11+, uv, Git, Node 22.12+, and local VS Code installed:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage4b-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage4b
```

Choose a new demo directory if it already exists. Keep the service terminal open; use its printed address and token-file path. A service already using port 8765 must be stopped explicitly by its owner or left running while this demo uses another `--port`.

1. Open `http://127.0.0.1:8765/`, paste the private local token, and register `/tmp/codetrace-stage4b-demo` with explicit trust.
2. In **Changes → Unstaged**, select `quantities.py`. Its newly introduced bare handler is at after-side lines 4–5. Click **Review unstaged snapshot**, then **Start deterministic review**. The inspected fingerprint is sent as a precondition.
3. The job moves through queued/running stages and completes with one PY001 warning. Open evidence to see matching before/after hunks and highlighted lines. Scope, provider, IDs, counts, skips, limitations, and unknown source attribution are visible. Copy the **Job ID**.
4. Open the demo's exact root in a trusted VS Code window using the extension's development host or the packaged extension. Set User Settings `codetrace.serviceUrl` to the same address and `codetrace.tokenFile` to the absolute token-file path printed by the backend. The token value never belongs in settings.
5. Run **CodeTrace: Open Review by ID** and paste that Job ID. The read-only review document and Reviews tree show the same finding ID. Select the finding or run **Open Finding Evidence** to open its matching saved after-side snapshot at lines 4–5.
6. Run **Start Deterministic Review** in VS Code, choose a scope, then open that returned Job ID from the dashboard's Reviews page. **Open Review in Dashboard** opens a credential-free `#review=UUID` link.

For a packaged installation:

```sh
npm --prefix extension run package
```

Use **Extensions → Install from VSIX** with `extension/codetrace-local-review-0.3.0.vsix`. It includes the MIT license and HTTP client, with no Python engine or credentials.

## Check behaviour

| Action | Expected result |
| --- | --- |
| Choose staged instead of unstaged | A separate run of HEAD → index; the demo warning exists only in unstaged inputs. |
| Choose untracked | Explicitly select 1–20 listed paths. No automatic inclusion of other candidates. Changes-page shortcut reviews its one selected file. |
| Watch a selected pending job | Both clients poll once per second after each response; status and execution stage remain separate. |
| Cancel a pending job | Queued work cancels immediately; running work shows a cooperative cancellation request. Very short jobs may finish before cancellation. |
| Retry failed/cancelled/interrupted work | A new job captures current saved inputs for the parent's scope/paths, with `retry_of` linking the original. Completed jobs need a new review. |
| Lose a submission response | Refresh recent reviews first. Repeating unchanged inputs in that mounted/connected client reuses its submission key; no automatic POST retry occurs. |
| Reload a review link | Session restoration opens the same persisted run. The fragment contains only its UUID. |
| Open an older job | Latest 20 appear per repository; use Open Review by ID for other retained jobs. Filtered/paginated history is 4C. |
| Save a change after completion | Opening evidence rejects a changed scope fingerprint. Historical finding metadata remains visible; start a new review for current code. |
| Review invalid/unsupported/deleted-only inputs | Skips and no-checks summaries stay explicit. Zero warnings does not establish safety. |
| Close a client or sign out | The backend keeps executing the job. Client polling stops; closing VS Code does not stop the service. |

Evidence freshness is checked on opening, not continuously. An already opened source view remains an immutable historical view; edits do not rewrite it. The backend does not store source/diff, so it cannot reconstruct evidence after inputs change. A fingerprint covers the entire reviewed scope, including **all** selected untracked paths, rather than only a finding's file. Either client may refuse evidence when another file in that scope changes. Filesystem collection is bounded but not atomic.

For restart testing, stop and start **your demo service** with the same data directory:

```sh
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage4b
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage4b
```

Reconnect VS Code and sign in again in the browser, then open the original Job ID. Completed job/finding IDs/results persist. Queued work resumes with its original fingerprint; running work is interrupted or honours cancellation and needs explicit retry. The extension requires that run's repository to match its trusted workspace; the dashboard link selects the run's repository context without silently changing shared active selection.

## Verification

```sh
npm --prefix dashboard run api:check
npm --prefix dashboard test
npm --prefix dashboard run build
npm --prefix dashboard exec -- playwright install chromium
npm --prefix dashboard run test:e2e
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix extension run test:vertical
```

`test:vertical` requires the built dashboard, installed dashboard Playwright dependencies/Chromium, and the prepared backend. It owns a disposable repository/service/profile: Chromium creates a review and opens evidence, the service restarts, and a real VS Code host opens the same job/finding IDs and validated evidence. It also submits a review from the editor and checks browser-cookie parity. `test:host` runs the editor portion without launching Chromium. Set `CODETRACE_VSCODE_EXECUTABLE` to use an installed editor, or allow the test runner to download the official test editor. Test repositories use staged baselines without creating commits.

See [verification status](status.md), [API reference](api.md), and [privacy](privacy.md). No model, source adapter, feedback, retained-data management UI, advanced history, or evaluation is claimed. Next checkpoint is **4C**, after owner testing/push.

Suggested commit: `feat: add shared dashboard and editor review workflow`.
