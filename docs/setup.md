# Setup

Development requires Python 3.11+, Git, Node.js 22.12+ (22 LTS recommended), and VS Code 1.95+ for the extension. Initial verification targets macOS. Remote and virtual workspaces are unsupported.

There are two independently runnable components during migration: the Stage 1 stdio inspector and the HTTP service with its built dashboard. The extension still uses stdio; it does not start, stop, or authenticate to the backend yet.

## Backend and CLI

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run `sh scripts/setup-backend.sh`. This installs the exact runtime/development dependencies from `backend/uv.lock` into `backend/.venv`. It does not install a model or read a repository. Set `PYTHON` when a specific Python 3.11+ executable is needed. The setup script fails if uv/Python is missing rather than installing tools automatically.

Start with `backend/.venv/bin/codetrace-server start`; this runs in the foreground. Use the `health`, `schema`, and `stop` subcommands from another terminal. They discover the service port and read its token from the same data directory. Use `--port` to override the port and `--data-dir` to select private local state. `CODETRACE_PORT` and `CODETRACE_DATA_DIR` provide optional defaults; explicit flags take precedence. No remote host option is exposed.

Defaults: port `8765`; on macOS, `~/Library/Application Support/CodeTrace`; on other supported POSIX systems, `$XDG_STATE_HOME/codetrace` or `~/.local/state/codetrace`. The directory must be user-owned with mode 0700; an existing directory with broader permissions is rejected, not silently changed. `access.token`, `service.json`, `service.lock`, `codetrace.sqlite3`, and backup files are private 0600 files.

The first successful start creates a token and initialises the private SQLite database before readiness. Discovery metadata identifies the running port/instance, not an authentication secret. Reusing a data directory starts with the same token and fresh browser sessions, while registrations/selection persist. `stop` requests authenticated shutdown and never signals a stored PID. A crash releases the operating-system lock; explicit restart replaces stale discovery. Conflicts and unavailable services produce actionable CLI error codes.

The [2A walkthrough](stage-2a.md) covers lifecycle/authentication; the [2B walkthrough](stage-2b.md) covers registering, inspecting, switching, backing up, and removing repositories. The [API reference](api.md) documents all implemented requests and responses, including the dashboard cookie/CSRF flow.

The backend depends on the existing `engine/` package through a locked editable path dependency. Keep both directories in their repository layout and use the documented uv setup; installing only `backend/` with a generic package installer will not resolve that local source automatically. The extension continues to bundle this same engine source when built.

For an existing 2A data directory, stop the previous process before upgrading, rerun setup, and restart. Its first 2B start adds schema 1 without deleting the access token. An unrecognised/corrupt/newer database fails startup visibly. Use the offline `backup` command and documented [database recovery](database.md), not manual state deletion as an upgrade strategy.

## Dashboard

After backend setup, run `sh scripts/setup-dashboard.sh`. It installs the locked browser dependencies, checks generated API types against the backend schema, and builds assets into `backend/src/codetrace_backend/dashboard_dist/`. This generated directory is ignored. A fresh checkout must build it; without it, `/` returns an actionable 503 while the API/CLI remain usable.

Start the backend explicitly and open its exact printed `http://127.0.0.1:<port>/` address. Open the private `access.token` file locally and paste its contents into the connection form. The dashboard never stores the token or CSRF secret in browser storage. Use the [3A walkthrough](stage-3a.md) for registration, diff, stale-snapshot, and removal checks.

For frontend editing, run `npm --prefix dashboard run watch` alongside the backend, then refresh the browser after each rebuild. There is no second browser-facing development server or CORS exception. After a backend contract change, run `npm --prefix dashboard run api:generate`, review the generated type diff, then rebuild. CI checks contract drift.

For browser tests, run `npm --prefix dashboard exec -- playwright install chromium`, then `npm --prefix dashboard run test:e2e`. The harness owns a disposable backend and synthetic repositories; do not point it at a normal service or repository. Its default port is 8899, configurable with `CODETRACE_E2E_PORT`. Generated reports and builds are ignored.

## Existing extension

Run `sh scripts/setup-dev.sh` from the project root. It checks Python, installs the locked development dependencies, copies the engine/license into the extension build, and compiles TypeScript. The runtime engine uses only Python's standard library.

For a repeatable first run, follow the [Stage 1 walkthrough](stage-1.md). For your own repository, launch **Run CodeTrace** with F5 and open its repository root in the development window. Run **CodeTrace: Open Local Review**. Multi-root windows ask which local folder to inspect.

| Setting | Default | Purpose |
| --- | --- | --- |
| `codetrace.pythonPath` | `python3` | Python 3.11+ executable; an absolute path is supported. No shell or `~` expansion. |
| `codetrace.exclusions` | `[]` | Additional path/component glob exclusions. Default sensitive/generated-file exclusions remain active. |

Python Path is a machine setting. Run **CodeTrace: Restart Engine** after changing either setting. No process is launched in an untrusted workspace. Trust the selected folder only if you intend to allow its local tooling to run.

Package with `npm --prefix extension run package`, then use **Install from VSIX** in VS Code. Packaging includes the engine and MIT license, but not Python or development dependencies. It does not publish the extension or install anything into your normal editor profile.

If the engine cannot start, check the **CodeTrace** output channel, interpreter setting, and Python version. If the folder is not the repository root, reopen the root. Process crashes require an explicit restart. Unsupported files show their skip reason in the tree.
