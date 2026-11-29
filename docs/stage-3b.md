# Checkpoint 3B: shared API in VS Code

Dashboard, VS Code, and CLI now use one local backend and registry. The extension is version 0.2.0; backend 0.4.0, API 1, and database schema 1 remain unchanged. These versions describe the 3B checkpoint. [4A](stage-4a.md) now adds backend 0.5.0/schema-2 CLI/API reviews; editor review controls and AI findings remain planned.

## Start a demo

From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage3b-demo
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage3b
```

Use another demo path if it already exists; the script refuses to overwrite a directory. If a service is already running from 3A, reuse it and its printed token path, or explicitly choose another data directory/port. Do not run two services on the same port.

Open `http://127.0.0.1:8765/`, sign in with the private token file, and explicitly register `/tmp/codetrace-stage3b-demo` with trust. Alternatively, in a second terminal:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage3b-demo --trust --make-active --name Demo --data-dir /tmp/codetrace-stage3b
```

In VS Code, open this project, select **Run CodeTrace Demo**, press F5, and enter the registered demo path. In the Extension Development Host, open **User Settings** and set:

```json
{
  "codetrace.serviceUrl": "http://127.0.0.1:8765",
  "codetrace.tokenFile": "/tmp/codetrace-stage3b/access.token"
}
```

The second setting is a path, never a token value. Use the actual absolute path printed by your service. Machine settings cannot be supplied by repository settings. The parent directory must be private/user-owned (0700) and the token a private regular file (0600); symlinked tokens are rejected. Only the exact loopback HTTP origin is accepted, without credentials, paths, or query strings.

Run **CodeTrace: Open Local Review**. The extension verifies API compatibility, reads its credential file, matches the workspace's canonical root to an existing registration, and requests scope metadata. It never creates a registration or starts the service.

## Manual acceptance checks

| Action | Expected result |
| --- | --- |
| Inspect the change tree | Separate staged/index, unstaged/saved, and untracked candidate groups. Branch and connection/limitation messages are visible. |
| Open staged `orders.py` | Empty before baseline; original index function after. |
| Open unstaged `orders.py` | Index function before; saved discount-related edits after. |
| Expand a file and select a range | Navigate to its after snapshot; a pure deletion opens its old snapshot. |
| Open `new helper.py` | Read the explicitly selected untracked file, with an empty before side. |
| Edit without saving, then refresh | Saved disk content remains the inspected input; dirty buffers are reported as excluded. |
| Refresh, save another edit, then open the old tree item | The fingerprint precondition rejects stale source and requires refresh. |
| Compare the same scope in the dashboard | Same registered repository and unchanged snapshot fingerprint. The API reference explains the exact hash field. |
| Switch dashboard selection to a different registration | Editor inspection stays bound to its selected trusted workspace; it does not alter shared active selection. |
| Use Open Dashboard | Open the configured local address without placing credentials in the URL. |
| Restart the backend, then inspect | Show restart/unavailable guidance; Reconnect to Backend loads a fresh connection. Persisted registrations remain. |
| Remove the registration from the dashboard, then refresh | Show registration guidance; repository files remain untouched. |
| Close/reopen or reconnect the editor | Backend remains running. No shutdown request is made by the extension. |
| Open an unregistered root or a subdirectory | Require explicit registration of the exact Git root; do not silently trust or register another location. |

Configuration changes clear the client and tree. Reconnect explicitly. The old Python Path, extension exclusions, and Restart Engine command are removed; limits/exclusions belong to the backend registration. Remote, virtual, and untrusted workspaces cannot connect. Full manual multi-root/untrusted UX and accessibility/theme audits remain release work.

## Automated verification

After backend and extension setup:

```sh
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix extension run test:host
npm --prefix extension run package
```

Unit tests use temporary private token files and disposable HTTP servers for address/authentication, bounds, errors, cancellation, canonical matching, pagination, restart, and navigation. Integration tests start an owned real backend and synthetic repository; cookie-authenticated and editor clients must agree on IDs/hashes across stale reads, reconnect, restart, and removal. These are protocol contract checks; the real browser workflow is covered separately by the dashboard's Chromium tests.

The actual VS Code host test uses an isolated profile, its own backend, and no normal user settings. It checks API parity, metadata without source, staged/unstaged diffs, new/deleted range navigation, untracked inspection, stale rejection, reconnect, final source/index contents, and backend readiness after the editor closes. It downloads a test editor unless `CODETRACE_VSCODE_EXECUTABLE` supplies one.

To validate the installed package in another isolated profile:

```sh
cd extension
CODETRACE_VSCODE_EXECUTABLE='/Applications/Visual Studio Code.app/Contents/MacOS/Code' CODETRACE_VSIX=codetrace-local-review-0.2.0.vsix npm run test:host
```

The package has no `engine/` directory, Python entry point, or credential. Test-owned service processes are cleaned up by the harness; application clients never manage backend lifecycle.

Both browser and editor types come from `contracts/api.d.ts`. Run `npm --prefix dashboard run api:generate` after an intentional backend contract change, then `npm --prefix dashboard run api:check`. No new HTTP operations were needed for 3B; the subsequent 4A review-job operations are documented in the API reference.

## Result and handoff

- **Stage 1:** safe saved-change inspection and native editor navigation, initially through stdio.
- **2A:** authenticated loopback service, explicit lifecycle, sessions, and CLI health.
- **2B:** SQLite registrations, trusted canonical roots, scoped change/diff APIs, persistence, and backup.
- **3A:** same-origin browser repository management and change inspection.
- **3B:** HTTP extension with shared contracts/data, private token-file access, and independent service lifecycle; the stdio implementation is retired.

The product at this checkpoint is a local Python change-inspection platform with browser, editor, and CLI access. It includes trust/authentication, persistent registrations/settings, multiple repositories, scoped ephemeral diffs, collection limits/skips, stale detection, and tested restart/reconnect behaviour. It does not yet provide automated review findings, review history, models, indexing, provenance, or evaluations.

Include the client/test changes, shared contract move, legacy deletions, setup/CI/package changes, and updated docs in the checkpoint. Planning/agent files, builds, credentials, profiles, and VSIX files stay ignored. Suggested commit: `feat: migrate VS Code inspection to shared backend API`.

Next is **4A**, persistent review-job infrastructure and one deterministic AST rule, after owner testing and checkpointing.
