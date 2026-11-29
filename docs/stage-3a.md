# Checkpoint 3A: dashboard change inspection

This checkpoint adds the browser repository/change workflow. The backend is version 0.4.0; API version 1 and database schema 1 are unchanged. The editor HTTP migration is implemented in [3B](stage-3b.md), and [4A](stage-4a.md) now adds CLI/API review jobs. Version/schema values here describe the original 3A checkpoint.

## Start and connect

From the project root, with Python 3.11+, Git, uv, and Node 22.12+ available:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
python3 scripts/create-demo.py /tmp/codetrace-stage3a-demo
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage3a
```

If a demo directory exists, choose a new path rather than overwriting it. If port 8765 is occupied, add `--port 8877` and use that address throughout. The service stays in the foreground; no browser/editor starts it silently.

Open `http://127.0.0.1:8765/`. Open `/tmp/codetrace-stage3a/access.token` locally and paste its contents into **Local access token**, then select **Connect**. Do not put it in a URL, command argument, screenshot, or committed file. The connection form clears on submission. A session cookie restores access after reload; restarting the service requires signing in again.

Select **Register repository**, enter `/tmp/codetrace-stage3a-demo`, give it a display name, and check the trust acknowledgement. Optional exclusions and collection limits are available before registration. The backend validates the canonical Git root and makes it the shared active selection.

## Check the workflow

| Action | Expected result |
| --- | --- |
| Inspect service summary | API 1, backend version, ready database/schema, and unconfigured model. |
| Select Staged, then `orders.py` | The empty-before baseline and original function from the index. |
| Select Unstaged, then `orders.py` | The original index function before; saved discount-related edits after. |
| Follow an old/new range link | Focus/scroll to the corresponding hunk, with separate before/after line numbers and change markers. |
| Select Untracked | Candidate paths appear; source is read only when a candidate is selected. |
| Select `new helper.py` | Empty-before and the saved helper source after. |
| Refresh changes | Recollect the current scope and clear the previous diff. |
| Inspect collection notes/settings | Skips, limitations, limits, and additional exclusions remain visible. |
| Refresh the browser | Session inspection restores CSRF; the active repository is loaded from the backend. |
| Register a second synthetic repository | Both registrations appear; selecting one switches the backend's shared active selection. |
| Select Remove registration, then Cancel | Nothing is removed; keyboard Escape also cancels the dialog. |
| Confirm Remove registration | Only registration metadata is removed. Files and Git state remain on disk. |
| Sign out, then reload | Connection form returns; the previous session cookie is revoked. |

To check staleness, select Unstaged and refresh without opening its file. Change and save `orders.py` outside the browser, then select it. The fingerprint precondition should reject the diff and show **Saved scope changed**. Select **Refresh changes**, then reopen the file. Unsaved editor changes are always excluded.

Use Tab/Shift+Tab to reach navigation, forms, file buttons, range links, and scrollable source. Check at a narrow window width: repository navigation moves above the workspace, old/new panes stack, and long code scrolls within the pane. The initial theme is light; full accessibility and theme audits remain release work.

In a second terminal, confirm shared selection or stop the service:

```sh
backend/.venv/bin/codetrace-server repositories active --data-dir /tmp/codetrace-stage3a
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage3a
```

Registrations/selection survive restart. Browser sessions do not. After restart, an action in the old page returns to the connection form and discards source from the workspace.

## Automated checks

```sh
backend/.venv/bin/ruff check backend scripts/export-openapi.py dashboard/test/server.py
backend/.venv/bin/ruff format --check backend scripts/export-openapi.py dashboard/test/server.py
backend/.venv/bin/python -m unittest discover -s backend/tests -v
npm --prefix dashboard run api:check
npm --prefix dashboard test
npm --prefix dashboard run build
npm --prefix dashboard exec -- playwright install chromium
npm --prefix dashboard run test:e2e
```

The browser harness starts its own disposable backend, state directory, and synthetic repositories without commits. Port 8899 must be free; override with `CODETRACE_E2E_PORT`. It does not connect to the service started above. Chromium is needed only for testing.

For frontend editing, use `npm --prefix dashboard run watch` and refresh the backend-served page after rebuilding. API types come from the Python schemas: run `npm --prefix dashboard run api:generate` after an intentional contract change and review the generated diff. CI checks these types before building/testing.

## Handoff

Include `dashboard/` source/configuration/lockfile/generated API types, the backend asset-serving changes/tests/version lock, setup/schema scripts, CI, and documentation. Generated browser dependencies, builds, reports, private state, and planning/agent files stay ignored. No service data or source snapshots belong in the commit.

This dashboard checkpoint provides saved Python change inspection, with no live filesystem polling or review UI. CLI/API reviews now exist in 4A; dashboard/editor review controls follow in 4B. Models/index/provenance remain planned. **Refresh repositories** reloads shared selection after another client changes it. Settings changes require explicit removal/re-registration. Source is rendered as escaped text and held in browser memory; developer tooling or the browser itself may retain data independently.

Suggested commit: `feat: add same-origin repository and changes dashboard`.

Follow [3B](stage-3b.md) to connect VS Code to the same service. Review-job implementation starts in 4A.
