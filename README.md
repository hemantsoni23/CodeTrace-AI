# CodeTrace

A local-first code intelligence and AI review platform for Python repositories, under development.

**Available now:** Stage 1's VS Code change inspector and checkpoint 2A's standalone local API/CLI foundation. The editor still starts its Python stdio engine for staged/unstaged saved snapshots and diffs. The backend can start, authenticate local clients, expose health/schema, and stop gracefully. Repository registration, the dashboard, review jobs, indexing, and AI review are later checkpoints.

The platform will let a developer register trusted local repositories, review saved changes, inspect evidence and shared history from a dashboard or editor, and run reproducible evaluations. Deterministic checks will work without a model; optional AI review will use an explicitly configured local runtime. Source attribution will report recorded evidence or user labels, with unknown as the default.

## Architecture roadmap

The diagram shows the **target platform**. Its API/authentication foundation is implemented; dashboard integration, repository state, jobs, review, and indexing are planned. The backend will own shared state as those capabilities are added.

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

The service is started explicitly, binds only to `127.0.0.1`, and is independent of the editor. Local token/session authentication is implemented. Repository allowlisting and bounded review jobs will be added before it reads repositories. The Stage 1 extension package remains a separate inspector until its HTTP migration.

## Try the local backend

Requires Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/), and macOS/POSIX. From the project root:

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage2a
```

Keep that terminal open. In a second terminal, from the same project directory:

```sh
backend/.venv/bin/codetrace-server health --data-dir /tmp/codetrace-stage2a
backend/.venv/bin/codetrace-server schema --data-dir /tmp/codetrace-stage2a
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage2a
```

The CLI reads the private local token file automatically. `health --public` returns minimal readiness without credentials. Detailed health currently reports database/model as `not_configured`; the service does not inspect repositories yet. See the [2A walkthrough](docs/stage-2a.md) and [HTTP API contract](docs/api.md).

```mermaid
sequenceDiagram
    participant CLI as Local CLI
    participant Files as Private local files
    participant API as Loopback API
    CLI->>Files: Acquire lock and load/create access token
    CLI->>API: Start explicitly on 127.0.0.1
    API->>Files: Publish port and instance ID
    CLI->>API: GET health, then authenticated status/schema
    API-->>CLI: Readiness or safe structured error
    CLI->>API: Authenticated shutdown request
    API-->>CLI: Stopping acknowledgement
    API->>Files: Remove discovery metadata
    Note over Files: Access token remains private for the next start
```

## Current inspection flow

This flow is **implemented**. The extension-owned stdio connection is the initial prototype; it will be replaced by the shared HTTP client in checkpoint 3B while retaining the Git/snapshot logic.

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
```

Backend tests include actual temporary loopback servers and CLI processes for startup, authentication, shutdown, port conflicts, and crash/restart. They read no repositories. API tests cover session/CSRF/origin/host checks, private-file permissions, safe errors, and request limits.

Real editor integration test on macOS:

```sh
cd extension
CODETRACE_VSCODE_EXECUTABLE='/Applications/Visual Studio Code.app/Contents/MacOS/Code' npm run test:host
```

The editor test uses a disposable profile and repository. It checks scope contents, diff display, range navigation, untracked inspection, restart, and unchanged source/index content. Without an executable override, the runner downloads a test editor.

## Delivery checkpoints

| Stage | Outcome | Progress |
| --- | --- | --- |
| 1 | Workspace and saved-change inspection | Implemented and verified locally. |
| 2 | Authenticated local backend, migrations, repository API, CLI start/health | 2A service/authentication foundation implemented; next is 2B, migrations and repository registration. |
| 3 | Dashboard changes workflow and extension migration to the shared API | Planned. |
| 4 | Persistent review jobs, offline findings, shared history and feedback | Planned; the first end-to-end platform milestone finishes at 4B. |
| 5 | Optional validated local-model review | Planned. |
| 6 | Incremental indexing and explainable related-context retrieval | Planned. |
| 7 | Source evidence, opt-in provenance adapter, and run comparison | Planned. |
| 8 | Labelled evaluation jobs, dashboard comparisons, and hardening | Planned. |
| 9 | Accessible clients, fresh installation/upgrade, documentation, and demo | Planned. |

Each stage is split into small runnable checkpoints in the [delivery plan](docs/stages.md). Focused tests accompany implementation; the broader evaluation milestone follows the review/context work. The roadmap is estimated at 12–16 working weeks, with actual duration dependent on implementation and validation. No accuracy or performance claims are made before measurement.

The two setup paths are explicit: `setup-backend.sh` prepares the locked API environment; `setup-dev.sh` prepares the existing extension. Dashboard startup instructions will follow when usable. README features, commands, and Mermaid diagrams are updated at each checkpoint to reflect implemented behaviour.

## Local package

```sh
npm --prefix extension run package
```

Use VS Code's **Extensions → Install from VSIX** to install `extension/codetrace-local-review-0.1.0.vsix`. The package contains the engine and MIT license, but requires an existing Python 3.11+ interpreter. Set **CodeTrace: Python Path** if `python3` is unavailable to your editor.

[Setup](docs/setup.md) · [Architecture](docs/architecture.md) · [HTTP API](docs/api.md) · [Stdio protocol](docs/protocol.md) · [Privacy](docs/privacy.md) · [Delivery stages](docs/stages.md) · [Status](docs/status.md)

Licensed under [MIT](LICENSE). Copyright © 2026 Hemant Soni.
