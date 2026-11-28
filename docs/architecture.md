# Architecture

The browser dashboard, VS Code extension, and CLI now use one shared local backend. The backend owns authentication, trusted repository registrations, persistence, and bounded Git snapshots. Review jobs and AI analysis remain planned.

## Shared inspection clients

```mermaid
flowchart LR
    Browser["Browser dashboard"] -->|session and CSRF| API["Loopback HTTP API"]
    Editor["VS Code extension"] -->|private token file| API
    CLI["Local CLI"] -->|private token file| API
    API --> Registry[("Private SQLite registry")]
    API --> Reader["Shared Git snapshot library"]
    Reader --> Git["Read-only Git and saved source"]
    API -->|ephemeral snapshots| Browser
    API -->|ephemeral snapshots| Editor
    Contract["Shared generated TypeScript contract"] -. types .-> Browser
    Contract -. types .-> Editor
```

Stage 1 established the saved-change and editor-navigation behaviour. Its stdio client, launcher, dispatcher, engine CLI, and protocol-only tests were retired after 3B HTTP parity tests passed. The `engine/` package now supplies only the shared Git/snapshot library imported by the backend. See the [historical protocol](protocol.md) for the prototype contract.

The reader is bound to a registered canonical root. It reads NUL-delimited Git metadata and blobs; staged compares HEAD with index, unstaged compares index with saved disk files, and untracked source requires explicit selection. No initial commit means an empty staged baseline. Exclusions, file/source limits, skip reasons, and old/new coordinates are shared across clients.

External diff drivers, text conversion, filesystem monitors, hooks, and lazy object fetching are disabled. Inspection executes no repository code, tests, installers, or model calls. Git commands are bounded and have a 15-second timeout; backend collection runs off the event loop under one inspection slot.

## Current implementation: Stage 2 service and registry

`backend/` contains a FastAPI/Uvicorn application and CLI with a locked environment. It exposes service/session control and registered-repository APIs. SQLite migrations run before readiness and store canonical roots, filesystem/Git identity, exclusions/limits, timestamps, and shared selection. The API rejects unregistered IDs and revalidates root/metadata identity for inspection. Registration is an explicit trust grant; deleting it clears only metadata and a matching active selection.

The backend imports the existing `engine/` package through a locked local path dependency. It does not maintain another Git/diff implementation. Metadata endpoints omit source; diff endpoints return bounded ephemeral snapshots and can require a previous fingerprint. One read worker slot is retained until actual work completes, including after client cancellation. No review worker, model, or persisted source snapshot exists yet.

```mermaid
flowchart LR
    Client["CLI or authenticated API client"] --> API["Repository routes"]
    API --> DB[("Private SQLite registry")]
    DB --> Identity["Canonical root and identity checks"]
    Identity --> Reader["Shared Git and snapshot package"]
    Editor["HTTP editor client"] --> API
    Reader --> Git["Read-only Git and saved source"]
    Reader --> Snapshot["Ephemeral metadata and diff"]
    Snapshot --> API
```

Private files also contain the reusable access token, process lock, and discovery metadata. Browser sessions are bounded, expiring, in-memory records; restart invalidates them. SQLite schema/application identity, migration rollback, foreign keys, and private backup behaviour are documented in [database operations](database.md).

The CLI uses HTTP over `127.0.0.1`, with no proxy/redirect handling. A process-held lock prevents duplicate service instances for a data directory; shutdown goes through the authenticated API, not a stored PID. Offline backup requires that service to be stopped. See the [decision record](decisions/0001-local-service.md), [API reference](api.md), and [repository walkthrough](stage-2b.md).

## Current implementation: 3A dashboard

`dashboard/` is a React/TypeScript client built by Vite. Built HTML and assets are served from the backend's origin at `/` and `/assets/`. No dev-origin allowance, proxy, CDN, analytics, or second application server is needed. Builds stay out of Git and are created explicitly during setup.

```mermaid
flowchart LR
    Browser["React dashboard"] -->|session and CSRF| API["Existing repository API"]
    API --> Registry[("Canonical roots and active selection")]
    API --> Reader["Shared Git and snapshot package"]
    API -->|metadata and fingerprint| Browser
    Browser -->|fingerprint precondition| Diff["Ephemeral diff endpoint"]
    Diff -->|old and new hunks| Browser
    Schema["Backend OpenAPI"] -->|generated and checked in CI| Types["Browser TypeScript contracts"]
```

The token is entered once and cleared from the form immediately on submission. Session inspection restores memory-only CSRF after reload; the HTTP-only cookie expires or is invalidated on restart. API 401 responses unmount the workspace and discard source. GET calls carry CSRF because browsers can omit Origin on same-origin reads. State-changing requests retain the existing Origin-plus-CSRF checks.

Repository management uses the existing registry with explicit trust, pagination, shared active selection, configurable registration settings, and metadata-only removal. Scope changes cancel pending reads and discard source. Stale fingerprint errors hide the diff and require refresh. Untracked candidates come from metadata; only an explicitly selected path is read. React renders source as text, with no HTML injection or repository logic in the client. Source, credentials, and selection are not written to browser storage.

The [dashboard decision](decisions/0002-dashboard.md) explains build/authentication choices and the [walkthrough](stage-3a.md) covers setup and checks.

## Current implementation: 3B editor

The extension connects only from a trusted local workspace and validates an exact `http://127.0.0.1:<port>` address. Its Node HTTP client follows no redirects and uses no environment proxy. It reads a bounded user-owned private token file for authenticated requests; token values never enter settings, URLs, webviews, or logs. Version/capability and service-instance checks give explicit incompatibility/restart guidance.

Canonical workspace matching scans paginated registrations and requires the exact registered root. The editor never silently registers a directory, starts/stops a service, or changes the dashboard's active selection. Metadata loads sequentially for the two tracked scopes; source is fetched on selection with a fingerprint precondition. Each navigation path is checked locally for traversal/symlink escape, and old/new line coordinates are bounded against the source snapshot.

Connection/refresh generations invalidate late results and obsolete tree items. Reconnect, configuration changes, and workspace changes dispose pending HTTP requests and clear client state. The request deadline is 30 seconds and the response cap 4 MiB. Sources live in read-only editor documents; VS Code may retain already opened text independently of the extension's map.

`contracts/api.d.ts` is generated from backend OpenAPI and imported by both TypeScript clients. It carries repository/snapshot models without copying Git or review logic. The backend remains 0.4.0/API 1/schema 1; the HTTP extension is 0.2.0. See the [3B walkthrough](stage-3b.md) and [decision](decisions/0003-editor-http.md).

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

The target diagram includes the implemented API/registry/dashboard/editor and planned review components. One explicitly started backend serves both clients. Initially one in-process worker will run review jobs across registered repositories; an external queue or deployed worker is not required. Polling exposes job progress. Job status (`queued`, `running`, `completed`, `failed`, `cancelled`, `interrupted`) stays separate from the running review stage. Idempotency, cancellation, retry relationships, and interrupted-job recovery will be persisted.

The backend binds to `127.0.0.1` on a configurable port. A restrictive local token file authenticates non-browser requests. The dashboard is served from the same origin and exchanges the entered token for an HTTP-only, same-site cookie; state-changing requests require origin checks and CSRF protection. Tokens never belong in URLs, logs, or browser storage. Unauthenticated health exposes minimal readiness only; detailed health is authenticated. No wildcard CORS or arbitrary unregistered review paths are accepted.

SQLite currently holds registrations and active selection. Future migrations add jobs/reviews/findings, feedback, retention settings, file/symbol index metadata, provenance evidence, and evaluation datasets/runs. Canonical roots stay local; source references use repository-relative paths. Full source, diffs, prompts, and transcripts are not retained by default. Future finding excerpts and metadata still require disclosure and deletion controls.

The dashboard will cover repository management, scoped diffs, jobs/findings, history/comparison, provenance, evaluation, and settings/data. Clients use the same typed contract and backend validation; neither reproduces review or attribution business logic. Indexing is incremental and bounded; related code is labelled as candidate context with selection reasons. A first review must not require whole-repository indexing.

## Migration checkpoints

1. **2A–2B complete:** the backend, CLI, API/authentication, migrations, and repository registry exist. The backend reuses the engine package.
2. **3A complete:** `dashboard/` provides the same-origin authentication/repository/change workflow.
3. **3B complete:** the extension uses HTTP with canonical-root matching, source preconditions, private token-file checks, version/restart diagnostics, and local navigation validation. No Python launcher or stdio path remains in the extension; the backend lifecycle is independent.
4. **4A–4B:** add persistent review jobs and the first deterministic finding visible from both clients. This completes the new first end-to-end milestone.

Framework choices and API schemas are recorded in 2A after checking official documentation. The backend and React/TypeScript/Vite dashboard are implemented; review/evaluation functionality remains planned. A future evaluation CLI may use shared services directly offline; commands that use the running API must document that distinction.

These boundaries reduce accidental path escape and execution through common Git integrations; they do not make trusted local tooling into a sandbox. Concurrent filesystem changes remain a limitation.

References: [VS Code tree views](https://code.visualstudio.com/api/extension-guides/tree-view), [workspace trust](https://code.visualstudio.com/api/extension-guides/workspace-trust), and [Git diff](https://git-scm.com/docs/git-diff).
