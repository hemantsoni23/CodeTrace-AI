# CodeTrace

A local-first code intelligence and AI review platform for Python repositories, under development.

**Available now:** a browser dashboard, the VS Code change inspector, and a local backend/CLI with authenticated repository registration, private SQLite metadata, scoped change/diff APIs, and backup. The dashboard uses the shared API; the editor still uses its stdio engine until checkpoint 3B. Review jobs, indexing, and AI review are planned.

The platform will let a developer register trusted local repositories, review saved changes, inspect evidence and shared history from a dashboard or editor, and run reproducible evaluations. Deterministic checks will work without a model; optional AI review will use an explicitly configured local runtime. Source attribution will report recorded evidence or user labels, with unknown as the default.

## Architecture roadmap

The diagram shows the **target platform**. The dashboard, API, authentication, repository registry, SQLite metadata, and Git snapshots are implemented. Editor HTTP integration, jobs, review, and indexing remain planned.

```mermaid
flowchart LR
    Dashboard["Browser dashboard"] -->|same-origin session| API["Python backend<br/>Loopback HTTP API"]
    Extension["VS Code extension"] -->|local token| API
    CLI["Local CLI"] -->|local token| API
    API --> Registry["Allowed repository roots"]
    API --> Jobs["Persistent jobs<br/>Bounded worker"]
    Jobs --> Pipeline["Snapshot and review pipeline"]
    Pipeline --> Git["Git changes and source"]
    Pipeline --> Context["Incremental symbol index<br/>Lexical and structural context"]
    Pipeline --> Checks["Deterministic checks"]
    Pipeline -. optional .-> Model["Local model runtime"]
    API --> DB[("Local SQLite database")]
    Pipeline --> DB
    Context --> DB
    Adapter["Opt-in source adapter"] -. recorded events .-> API
```

The service is started explicitly, binds only to `127.0.0.1`, and reads only explicitly registered trusted roots. Registration/selection metadata persists locally; source and diff snapshots do not. The Stage 1 extension remains a separate client until its HTTP migration.

## Try the dashboard

Requires Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/), Git, and Node.js 22.12+ (Node 22 LTS recommended). From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
python3 scripts/create-demo.py /tmp/codetrace-stage3a-demo
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage3a
```

Open **http://127.0.0.1:8765/**. Paste the contents of the private `access.token` file at the location printed by the service. Register `/tmp/codetrace-stage3a-demo`, check the trust acknowledgement, then inspect staged, unstaged, and explicitly selected untracked files. Removing a registration keeps repository files on disk.

The built React dashboard is served by the backend; there is one running service and no development CORS exception. Session restoration uses an HTTP-only cookie and memory-only CSRF. Collection notes and stale-snapshot errors are visible. See the [dashboard walkthrough](docs/stage-3a.md) for expected output and manual checks.

```mermaid
sequenceDiagram
    actor Developer
    participant Browser as Dashboard
    participant API as Same-origin backend
    participant DB as Local registry
    Developer->>API: Start service explicitly
    Browser->>API: Load built dashboard
    Developer->>Browser: Enter local token
    Browser->>API: Exchange token for session
    API-->>Browser: HTTP-only cookie and memory-only CSRF
    Developer->>Browser: Register a root with explicit trust
    Browser->>API: Register and select repository
    API->>DB: Persist canonical identity and selection
    Browser->>API: Request scoped change metadata
    API-->>Browser: Paths, skips, and snapshot fingerprint
    Developer->>Browser: Select a file
    Browser->>API: Request diff with fingerprint precondition
    API-->>Browser: Old/new hunks or refresh-required error
```

## Try the local backend

Requires Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/), and macOS/POSIX. From the project root:

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage2b
```

Keep that terminal open. In a second terminal, from the same project directory:

```sh
backend/.venv/bin/codetrace-server health --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server schema --data-dir /tmp/codetrace-stage2b
```

The CLI reads the private token file automatically. Detailed health shows a ready schema-1 database, registration count, and unconfigured model. `health --public` returns minimal readiness. The [API reference](docs/api.md) includes all endpoint addresses, request bodies, query fields, responses, authentication, errors, and curl examples; the authenticated OpenAPI schema can be imported into a local API tool.

Create and register a synthetic repository without making a commit:

```sh
python3 scripts/create-demo.py /tmp/codetrace-stage2b-demo
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage2b-demo --trust --name Demo --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories list --data-dir /tmp/codetrace-stage2b
```

Use the UUID returned by registration:

```sh
repo_id='<returned UUID>'
backend/.venv/bin/codetrace-server repositories changes "$repo_id" --scope unstaged --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories diff "$repo_id" --scope staged --data-dir /tmp/codetrace-stage2b
backend/.venv/bin/codetrace-server repositories diff "$repo_id" --scope untracked --path 'new helper.py' --data-dir /tmp/codetrace-stage2b
```

`repositories select` switches the shared active selection; `repositories remove` deletes registration metadata without deleting repository files. Stop with `codetrace-server stop` before using `codetrace-server backup`. See the [2B walkthrough](docs/stage-2b.md) for the full restart/removal test and [database operations](docs/database.md) for recovery.

```mermaid
sequenceDiagram
    participant CLI as Local CLI
    participant Files as Private local files
    participant API as Loopback API
    participant DB as Private SQLite registry
    CLI->>Files: Acquire lock and load/create access token
    CLI->>API: Start explicitly on 127.0.0.1
    API->>DB: Apply transactional migrations
    API->>Files: Publish port and instance ID
    CLI->>API: Register a root with explicit trust
    API->>DB: Store canonical identity and settings
    CLI->>API: Request scoped changes or diff
    API->>DB: Resolve registered root
    API-->>CLI: Bounded snapshot or safe error
    CLI->>API: Authenticated shutdown request
    API-->>CLI: Stopping acknowledgement
    API->>Files: Remove discovery metadata
    Note over Files: Access token remains private for the next start
```

## Current inspection flow

This editor flow is **implemented**. The backend now reuses the same Git/snapshot package behind authenticated repository-ID routes. The editor's transport will change to HTTP in checkpoint 3B.

```mermaid
flowchart TD
    Open["Open Local Review or Refresh Changes"] --> Trust{"Trusted local workspace?"}
    Trust -->|No| Disabled["Show trust or workspace guidance"]
    Trust -->|Yes| Engine["Start isolated Python stdio engine"]
    Engine --> Repo{"Valid canonical Git root?"}
    Repo -->|No| Error["Show actionable repository error"]
    Repo -->|Yes| Scopes["Collect separate change scopes"]
    Scopes --> Staged["Staged: HEAD to index"]
    Scopes --> Unstaged["Unstaged: index to saved files"]
    Scopes --> Untracked["Untracked: list first, read on selection"]
    Staged --> Bounds["Validate paths, exclusions, and limits"]
    Unstaged --> Bounds
    Untracked --> Bounds
    Bounds --> Tree["Change tree and visible skip reasons"]
    Tree --> Diff["Read-only before/after snapshot diff"]
    Diff --> Range["Navigate to old or new changed lines"]
```

## Try the VS Code inspector

Prerequisites: VS Code 1.95+, Python 3.11+, Git, and Node.js 22+ for development. Initial support targets local macOS workspaces.

```sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage1-demo
```

Open this project in VS Code. In **Run and Debug**, select **Run CodeTrace Demo**, press **F5**, and accept the demo directory when prompted. In the new Extension Development Host, run **CodeTrace: Open Local Review** from the Command Palette.

You should see:

- **Staged:** `orders.py` contains the original function from the index.
- **Unstaged:** `orders.py` adds a `discount` parameter in the saved file.
- **Untracked:** `new helper.py` is listed separately and inspected only when selected.

Click a file to open its read-only snapshot diff. Expand a changed file and click a range to navigate to the changed lines. Edit a file, save it, and use **CodeTrace: Refresh Changes** to collect another snapshot.

The demo creates a temporary repository and an index baseline without making a commit. Setup and tests do not stage, commit, or push this project's files. See the [Stage 1 walkthrough](docs/stage-1.md) for expected output and additional checks.

## Stage 1 behaviour

- Trusted local Git workspace selection, including a choice for multi-root windows.
- Explicit staged/index and unstaged/disk separation, including repositories without an initial commit.
- Native change tree, snapshot diffs, and old/new changed-line navigation.
- Explicit untracked inspection and visible skip reasons for unsupported or excluded files.
- Workspace path validation, symlink exclusions, bounded Git commands, and source limits.
- Versioned JSON-lines protocol, interpreter diagnostics, explicit restart, and graceful shutdown.

Snapshots use saved files. Unsaved editor buffers are excluded. Limits are 20 Python files, 512 KiB per file, and 200 KiB of combined old/new source per scope. The extension does not execute repository code, change its index, or make network requests during inspection.

## Tests

```sh
backend/.venv/bin/ruff check backend
backend/.venv/bin/ruff format --check backend
backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix extension test
npm --prefix dashboard run api:check
npm --prefix dashboard test
npm --prefix dashboard run build
npm --prefix dashboard exec -- playwright install chromium
npm --prefix dashboard run test:e2e
```

Backend tests use temporary loopback services and synthetic Git repositories for trust/registration, scope correctness, persistence, safe removal, migrations, backup, concurrency, and lifecycle. They never run repository code or commit changes. API tests also cover authentication, safe errors, and request/response bounds.

Dashboard tests cover API credentials/CSRF, escaped source, stale and late responses, and untracked opt-in. Chromium integration tests exercise the built dashboard against a disposable backend, including reload, session expiry, removal, keyboard access, and a mobile viewport. They use port 8899 by default; set `CODETRACE_E2E_PORT` if it is occupied. Browser installation is a development/test step, not an application requirement.

Real editor integration test on macOS:

```sh
cd extension
npm run test:host
```

The editor test downloads a test editor, matching CI, and uses a disposable profile and repository. It checks scope contents, diff display, range navigation, untracked inspection, restart, and unchanged source/index content. The test runner supports current macOS app bundles whose executable is named `Code`.

To use an existing editor instead, set `CODETRACE_VSCODE_EXECUTABLE='/Applications/Visual Studio Code.app/Contents/MacOS/Code'` before `npm run test:host`.

## Delivery checkpoints

| Stage | Outcome | Progress |
| --- | --- | --- |
| 1 | Workspace and saved-change inspection | Implemented and verified locally. |
| 2 | Authenticated local backend, migrations, repository API, CLI start/health | 2A and 2B implemented and verified locally. |
| 3 | Dashboard changes workflow and extension migration to the shared API | 3A dashboard implemented; next is 3B editor HTTP migration. |
| 4 | Persistent review jobs, offline findings, shared history and feedback | Planned; the first end-to-end platform milestone finishes at 4B. |
| 5 | Optional validated local-model review | Planned. |
| 6 | Incremental indexing and explainable related-context retrieval | Planned. |
| 7 | Source evidence, opt-in provenance adapter, and run comparison | Planned. |
| 8 | Labelled evaluation jobs, dashboard comparisons, and hardening | Planned. |
| 9 | Accessible clients, fresh installation/upgrade, documentation, and demo | Planned. |

Each stage is split into small runnable checkpoints in the [delivery plan](docs/stages.md). Focused tests accompany implementation; the broader evaluation milestone follows the review/context work. The roadmap is estimated at 12–16 working weeks, with actual duration dependent on implementation and validation. No accuracy or performance claims are made before measurement.

Setup is explicit: `setup-backend.sh` prepares the locked API environment; `setup-dashboard.sh` builds the browser assets after backend setup; `setup-dev.sh` prepares the existing extension. README features, commands, and Mermaid diagrams are updated at each checkpoint to reflect implemented behaviour.

## Local package

```sh
npm --prefix extension run package
```

Use VS Code's **Extensions → Install from VSIX** to install `extension/codetrace-local-review-0.1.0.vsix`. The package contains the engine and MIT license, but requires an existing Python 3.11+ interpreter. Set **CodeTrace: Python Path** if `python3` is unavailable to your editor.

[Setup](docs/setup.md) · [Architecture](docs/architecture.md) · [API reference](docs/api.md) · [Database operations](docs/database.md) · [Stdio protocol](docs/protocol.md) · [Privacy](docs/privacy.md) · [Delivery stages](docs/stages.md) · [Status](docs/status.md)

Licensed under [MIT](LICENSE). Copyright © 2026 Hemant Soni.
