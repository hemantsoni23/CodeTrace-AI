# Architecture

The platform target is a shared local backend with a browser dashboard, VS Code client, and CLI. Stage 1 supplies the stdio inspector; Stage 2 supplies the authenticated API, persisted repository registry, and scoped Git snapshots. Both use the same engine package but remain separate clients until the editor's HTTP migration. Review jobs and the dashboard remain planned.

## Current implementation: Stage 1

```mermaid
flowchart LR
    UI[VS Code native change tree] -->|versioned JSON lines over stdio| Engine[Python engine]
    Engine --> Git[Read-only Git metadata and blobs]
    Engine --> Disk[Bounded saved-file reads]
    Engine -->|ephemeral snapshots| UI
    UI --> Diff[Read-only diff and range navigation]
```

The extension handles trust, workspace selection, interpreter settings, change display, and navigation. It starts a single Python child on an explicit command, with `-I` and an absolute bundled launcher. Repository modules and `PYTHONPATH` cannot replace engine imports. No shell is used to launch the engine.

The engine is bound to the canonical repository root. It reads NUL-delimited Git raw metadata and blob objects. Staged changes compare HEAD with the index; a repository without an initial commit has an empty staged baseline. Unstaged changes compare the index with saved disk content. Untracked paths are listed separately and require explicit selection before reading.

External diff drivers, text-conversion filters, filesystem monitors, hooks, and lazy object fetching are disabled for engine commands. Missing local Git objects are not downloaded during inspection. The engine runs no repository code, tests, installs, or model calls. Git commands have a 15-second timeout and bounded output. Source snapshots have file-count, file-size, and total-context limits; unsupported content is flagged rather than silently analysed.

The repository layer computes before/after snapshots, changed ranges, and display diffs. A scope/content fingerprint identifies the collected data. The extension opens those snapshots through a read-only content provider. New-side ranges navigate within the after snapshot; deleted ranges navigate within the before snapshot. Neither is assumed to match an unsaved editor buffer.

Collection is performed off Python's event loop. Request handling is sequential. The extension correlates response IDs, bounds startup/request timeouts, and requires explicit restart after a crash. No database, HTTP listener, model provider, or whole-repository index is part of Stage 1.

## Current implementation: Stage 2 service and registry

`backend/` contains a FastAPI/Uvicorn application and CLI with a locked environment. It exposes service/session control and registered-repository APIs. SQLite migrations run before readiness and store canonical roots, filesystem/Git identity, exclusions/limits, timestamps, and shared selection. The API rejects unregistered IDs and revalidates root/metadata identity for inspection. Registration is an explicit trust grant; deleting it clears only metadata and a matching active selection.

The backend imports the existing `engine/` package through a locked local path dependency. It does not maintain another Git/diff implementation. Metadata endpoints omit source; diff endpoints return bounded ephemeral snapshots and can require a previous fingerprint. One read worker slot is retained until actual work completes, including after client cancellation. No review worker, dashboard, model, or persisted source snapshot exists yet.

```mermaid
flowchart LR
    Client["CLI or authenticated API client"] --> API["Repository routes"]
    API --> DB[("Private SQLite registry")]
    DB --> Identity["Canonical root and identity checks"]
    Identity --> Reader["Shared Git and snapshot package"]
    Editor["Existing stdio inspector"] --> Reader
    Reader --> Git["Read-only Git and saved source"]
    Reader --> Snapshot["Ephemeral metadata and diff"]
    Snapshot --> API
```

Private files also contain the reusable access token, process lock, and discovery metadata. Browser sessions are bounded, expiring, in-memory records; restart invalidates them. SQLite schema/application identity, migration rollback, foreign keys, and private backup behaviour are documented in [database operations](database.md).

The CLI uses HTTP over `127.0.0.1`, with no proxy/redirect handling. A process-held lock prevents duplicate service instances for a data directory; shutdown goes through the authenticated API, not a stored PID. Offline backup requires that service to be stopped. See the [decision record](decisions/0001-local-service.md), [API reference](api.md), and [repository walkthrough](stage-2b.md).

## Target shared platform

```mermaid
flowchart LR
    Dashboard["Same-origin dashboard"] --> API["Versioned loopback API"]
    Extension["VS Code client"] --> API
    CLI["CLI start, health, and job commands"] --> API
    API --> Repositories["Canonical repository registry"]
    API --> Jobs["Persistent jobs and bounded worker"]
    Jobs --> Review["Snapshot and review pipeline"]
    Review --> Reader["Shared Git and path validation"]
    Review --> Index["Incremental symbols and lexical context"]
    Review --> Checks["Deterministic provider"]
    Review -. optional .-> Model["Local model provider"]
    API --> Storage[("SQLite migrations and metadata")]
    Review --> Storage
    Index --> Storage
    Adapter["Opt-in provenance adapter"] -. recorded evidence .-> API
```

The target diagram includes the implemented API/registry and planned dashboard/review components. One explicitly started backend will serve both clients. Initially one in-process worker will run review jobs across registered repositories; an external queue or deployed worker is not required. Polling exposes job progress. Job status (`queued`, `running`, `completed`, `failed`, `cancelled`, `interrupted`) stays separate from the running review stage. Idempotency, cancellation, retry relationships, and interrupted-job recovery will be persisted.

The backend will bind to `127.0.0.1` on a configurable port. A restrictive local token file authenticates non-browser requests. The dashboard is served from the same origin and exchanges the entered token for an HTTP-only, same-site cookie; state-changing requests require origin checks and CSRF protection. Tokens never belong in URLs, logs, or browser storage. Unauthenticated health exposes minimal readiness only; detailed health is authenticated. No wildcard CORS or arbitrary unregistered review paths are accepted.

SQLite currently holds registrations and active selection. Future migrations add jobs/reviews/findings, feedback, retention settings, file/symbol index metadata, provenance evidence, and evaluation datasets/runs. Canonical roots stay local; source references use repository-relative paths. Full source, diffs, prompts, and transcripts are not retained by default. Future finding excerpts and metadata still require disclosure and deletion controls.

The dashboard will cover repository management, scoped diffs, jobs/findings, history/comparison, provenance, evaluation, and settings/data. Clients use the same typed contract and backend validation; neither reproduces review or attribution business logic. Indexing is incremental and bounded; related code is labelled as candidate context with selection reasons. A first review must not require whole-repository indexing.

## Migration checkpoints

1. **2A–2B complete:** the backend, CLI, API/authentication, migrations, and repository registry exist. Both inspection transports reuse the engine package.
2. **3A:** introduce `dashboard/` and its same-origin authentication/repository/change workflow.
3. **3B:** replace the extension's process transport with an authenticated HTTP client after shared-contract and navigation parity tests pass. Move reusable Python services into the backend package, update setup/imports/tests, and retire the extension-bundled launcher/stdio path. The editor no longer owns backend shutdown.
4. **4A–4B:** add persistent review jobs and the first deterministic finding visible from both clients. This completes the new first end-to-end milestone.

Framework choices and API schemas are recorded in 2A after checking official documentation. The `backend/` package exists; the planned React/TypeScript/Vite dashboard has not been created. A future evaluation CLI may use shared services directly offline; commands that use the running API must document that distinction.

These boundaries reduce accidental path escape and execution through common Git integrations; they do not make trusted local tooling into a sandbox. Concurrent filesystem changes remain a limitation.

References: [VS Code tree views](https://code.visualstudio.com/api/extension-guides/tree-view), [workspace trust](https://code.visualstudio.com/api/extension-guides/workspace-trust), and [Git diff](https://git-scm.com/docs/git-diff).
