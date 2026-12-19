# Architecture

The browser dashboard, VS Code extension, and CLI now use one shared local backend. The backend owns authentication, trusted repository registrations, persistence, and bounded Git snapshots. Checkpoints 4A–4B add persistent jobs, one deterministic rule, and shared review controls/evidence in both clients; Stage 5 adds the optional local-model provider, all-client configuration and an initial real-model sample.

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

The backend imports the existing `engine/` package through a locked local path dependency. It does not maintain another Git/diff implementation. Metadata endpoints omit source; diff endpoints return bounded ephemeral snapshots and can require a previous fingerprint. One read worker slot is retained until actual work completes, including after client cancellation. The backend now has one review worker and metadata/findings storage through 4A; no model or persisted source snapshot exists.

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

`contracts/api.d.ts` is generated from backend OpenAPI and imported by both TypeScript clients. It carries repository/snapshot models without copying Git or review logic. The HTTP extension is now 0.9.0/API 1; backend 0.15.0 uses database schema 8. See the [3B walkthrough](stage-3b.md) and [decision](decisions/0003-editor-http.md).

## Current implementation: 4A review jobs

The current service initialises schema 8, recovers review/index/evaluation lifecycle state, and starts one shared job worker before publishing readiness. API submission first captures a bounded scope fingerprint, then commits a queued job with normalized request metadata and optional hashed idempotency key. No raw source enters SQLite. A claim transaction permits one running review, index or evaluation job, selected by global FIFO order.

```mermaid
flowchart TD
    Submit["Submit scoped review"] --> Queue["Persist queued metadata"]
    Queue --> Claim["Claim running job"]
    Claim --> Collect["collecting_context: recollect expected fingerprint"]
    Collect --> Check["running_checks: PY001 before/after AST"]
    Check --> Validate["validating: paths, ranges, AST and deduplication"]
    Validate --> Recheck["Recheck finish-time staleness"]
    Recheck --> Commit["Atomically persist completed result and findings"]
    Collect -->|Inputs changed or collection fails| Failed["Failed: no partial findings"]
    Check -->|Cancellation checkpoint| Cancelled["Cancelled or interrupted: no partial findings"]
    Validate -->|Invalid evidence| Failed
```

Lifecycle status is independent of execution stage. Queued cancellation is immediate; running cancellation is recorded durably and signalled cooperatively between Git commands/files and during AST traversal. Final persistence checks cancellation under the same write transaction, so an accepted pending cancellation wins over completion. Graceful shutdown waits for owned work, interrupts active execution, and preserves queued jobs. Startup resumes queued jobs with preconditions and marks running jobs interrupted (or cancelled when already requested). Explicit retry creates a new linked job from fresh saved inputs.

PY001 finds a bare handler with a pass-only body on changed after-side lines, compares baseline counts within named scopes, and independently validates location/AST evidence before deduplicating findings. Parse/bound failures, unsupported/deleted-only files, no-checks cases, and rule limitations are disclosed. The rule is a warning heuristic; moves/renames/replacements can be missed or misclassified. Attribution remains unknown and no model is involved.

Results store stable IDs, static explanatory text, paths/line ranges, analyzed fingerprints, settings/counts/skips/limitations, timestamps and safe errors. Completion records a final freshness check; later changes require another comparison. Removing a registration cascades jobs/findings and never recreates deleted records from an in-flight worker. Backups retain prior metadata. The worker is bounded at 100 pending jobs, 1,000 retained jobs, and 100 findings/job; repository limits and post-parse AST traversal bounds also apply.

Five new authenticated operations and the CLI expose submit/list/detail/cancel/retry. Both clients now expose review controls and finding/evidence views through these operations. See the [4A walkthrough](stage-4a.md), [API reference](api.md), and [job decision](decisions/0004-review-jobs.md).

## Current implementation: 4B review clients

The dashboard submits from an inspected snapshot or an explicit scope form, and resolves `#review=UUID` links to repository/run detail. React cleanup aborts obsolete reads and discards source on selection/session changes. Native VS Code Reviews tree items open read-only job documents and validated snapshot evidence. Both clients poll selected pending jobs with a one-second delay after each response, stop on errors, retain ambiguous mutation keys in memory, and offer explicit cancel/retry/refresh. Latest 20 jobs and opening by UUID provide initial shared history.

Evidence requests carry the original fingerprint and all selected untracked paths. Clients validate identity/scope/hash, finding membership, and added after-side ranges; the editor also revalidates workspace-relative paths. A changed snapshot leaves the original finding visible and refuses source navigation. No stored source snapshot or duplicated rule engine is introduced. See the [client decision](decisions/0005-review-clients.md) and [walkthrough](stage-4b.md).

## Current implementation: 4C history and data management

Schema 3 adds separate explicit finding ratings and a global opt-in retention policy. The existing list endpoint supports repository/status/scope/aware created-time bounds, stable newest-first ordering and offset pages. New authenticated routes read/write feedback, delete finished jobs/history, and read/write/apply retention. Clients preserve original review results and keep metadata in memory. Native confirmations and dashboard dialogs disclose scope, pending protection, cascades and independent backups.

The review worker prunes terminal history at startup and approximately every minute between jobs; manual pruning shares the implementation. SQLite transactions/foreign keys cascade findings/feedback, clear submission keys and detach retry parents without touching source or registrations. No source snapshot persistence or client database is added. See the [decision](decisions/0006-history-retention.md) and [walkthrough](stage-4c.md).

## Current implementation: Stage 5 optional provider

The worker selects a typed deterministic/local-model provider from persisted job configuration. Model mode builds bounded numbered changed-line context, checks exact runtime/installed-model metadata, requests schema-constrained non-streaming chat, and independently validates every candidate's supplied after-side location. One invalid-output retry shares the original deadline; no other provider is substituted. Cancellation closes the async HTTP wait. FixtureProvider is internal to tests and labels its results as fixture.

HTTPX2 is promoted from the existing lock's test dependencies to runtime use, with environment proxies/redirects disabled and response limits. Source remains ephemeral except text the model may quote in validated findings. Schema 4 adds provider/options/stage-overlay columns without rebuilding tables. CLI/API submission/readiness, explicit dashboard/native model selection and compatible result readers are implemented. Readiness sends no source; source enters the runtime only in a submitted model job. Client configuration changes invalidate prior checks. The [5B walkthrough](stage-5b.md) and [sample report](model-verification.md) document the complete flow. See the [decision](decisions/0007-local-model-provider.md) and [walkthrough](stage-5a.md).

## Current implementation: 6A Python index

The indexing package extracts bounded functions, async functions, classes, imports and candidate call names from saved tracked files and explicitly selected untracked files. Definitions retain their lexical parent, decorator-inclusive range and definition line. Source hashes plus Python/extractor version enable cache reuse. UTF-8/parser failures, excluded paths, skips, bounds and truncation are visible; syntax names are not resolved dependencies.

Schema 5 adds separate index jobs and current-generation/file/symbol tables. The existing worker uses transactional FIFO claims across both job tables, with one active job and shared capacity. A refresh reads through the registered root using bounded no-follow directory-relative reads, validates inputs again and atomically publishes only completed generations. Unchanged metadata rows remain, changed/removed paths are replaced, and failure/cancellation preserves the previous generation. Progress and clear/cancel/retry are exposed in the dashboard and CLI, with eight authenticated API operations.

```mermaid
flowchart LR
    Dashboard["Dashboard Index page"] --> API["Authenticated index API"]
    CLI["Index CLI commands"] --> API
    API --> Queue["Shared FIFO review and index worker"]
    Queue --> Reader["Registered root and bounded saved-file reads"]
    Reader --> AST["AST metadata and content hashes"]
    AST --> Validate["Input recheck and cancellation guard"]
    Validate --> Store[("Atomic SQLite generation, files and symbols")]
    Store --> API
```

Index generations are historical (`freshness: not_checked`), separate from review fingerprints. No model context is selected from them in 6A. Review-history retention excludes index jobs; index clear removes the repository's index metadata/history and refuses pending work. Backups are independent. See the [decision](decisions/0008-incremental-python-index.md) and [walkthrough](stage-6a.md). 6B implements search and source retrieval with explicit freshness checks, described below.

## Current implementation: 6B search and review context

Schema 6 adds bounded AST identifier-frequency rows and nullable review-context options, preserving existing job tables/keys/results. Index refresh uses the updated extractor version; old generations keep filename/symbol search until refreshed. Parameterized SQLite queries rank literal filename/symbol matches and up to eight casefolded identifiers. Results are stable within a generation, paged and historical; scores and syntactic links are heuristics.

Checked source requires current generation/file membership/hash, reopens the registered root and current file policy, then uses the bounded no-follow reader. It returns at most 200 numbered lines/32 KiB source from a file up to 2 MiB. Source/hash mismatch is refused. Explicit opening can use an explicitly indexed untracked path; automatic related selection cannot.

The context selector starts with the existing changed-line payload. Diff + AST reserves part of the same byte budget for enclosing definitions and imports from the snapshot after-side. Related mode ranks indexed candidates from calls/imports/identifiers, excludes every changed snapshot path and rereads up to ten candidates with at most 8 MiB total source. At most five related files/40 context references fit the 1–16 KiB model-input budget. Selection has a separate cooperative 15-second deadline. Missing index, invalid syntax, stale candidates and insufficient budget are reported with fallback to available AST/diff context.

```mermaid
sequenceDiagram
    participant Client as Dashboard or CLI
    participant API as Context preview API
    participant Snapshot as Saved scope reader
    participant Selector as Bounded context selector
    participant Index as Historical index metadata
    participant Source as Checked saved worktree
    Client->>API: Scope, mode and byte budget
    API->>Snapshot: Collect with optional fingerprint precondition
    Snapshot-->>Selector: Ephemeral selected after-side content
    Selector->>Selector: Diff baseline and optional enclosing AST/imports
    opt Related mode and existing generation
        Selector->>Index: Rank syntactic and identifier candidates
        Selector->>Source: Check tracked policy, generation and hash
        Source-->>Selector: Bounded fresh excerpts or visible omissions
    end
    Selector-->>Client: Exact bounded model input and selection report
```

Preview is an authenticated POST requiring browser write proof but creates no job and makes no model call. Local-model jobs use the same selector; default diff-only and deterministic behavior remain compatible. Related snippets live separately from changed files in the prompt. Existing output validation uses only supplied changed after-side evidence. Completion separately rechecks selected related hashes; true/false/null is a historical check, not a live guarantee.

Clients display selection metadata and escaped checked source. VS Code uses a native search picker/read-only excerpts and context-mode prompts; the dashboard/CLI also preview source offline. Persisted results contain options/references/reasons/omissions, never the model-input payload. See the [decision](decisions/0009-search-review-context.md), [API reference](api.md) and [6B walkthrough](stage-6b.md).

## Current implementation: 7A provenance contracts

The provenance package owns validated source labels, fixture-event metadata and conservative range resolution. Labels are independent rows bound to repository/scope/snapshot/file hashes, selected untracked paths and optional changed after-side ranges. Creation recollects the exact submitted fingerprint through the shared reader; an identical normalized target/kind deduplicates. Conflicting reports remain separate rather than overwriting evidence. Reading a report recollects a bounded snapshot and classifies only its added after-side ranges, with at most 200 segments/file. Missing/partial/conflicting/mixed labels do not become a complete human/AI claim.

Four authenticated operations and CLI commands expose current snapshot reports, label creation, paginated historical metadata and individual deletion. The dashboard Provenance page and native editor commands share backend resolution. Findings inspect labels through a sidecar request with the original scope/fingerprint/selected paths; existing stored findings and reviewing-model identity remain unchanged. No source is returned by provenance endpoints.

```mermaid
sequenceDiagram
    participant Client as Dashboard, editor or CLI
    participant API as Provenance API
    participant Reader as Registered saved-snapshot reader
    participant Store as Private provenance tables
    Client->>API: Explicit label, scope, fingerprint and target
    API->>Reader: Collect and validate exact saved change
    Reader-->>API: Transient bounded source and changed ranges
    API->>Store: Deduplicate and persist self-report metadata
    Client->>API: Inspect current or pinned snapshot labels
    API->>Reader: Recollect with optional fingerprint precondition
    API->>Store: Read matching labels and fixture evidence
    API->>API: Resolve changed ranges and disclose conflict and gaps
    API-->>Client: Metadata-only badges, references and limits
```

Schema 7 creates label/event tables and indexes without rebuilding review/history tables. Repository deletion cascades provenance; job retention and index clear are independent. Capacity is 500 labels and 500 fixture events per repository. An exact restored fingerprint can match historical labels again; this is content binding, not edit lineage.

`ProvenanceAdapter` defines support/validation/normalisation boundaries. Only an unsupported, explicitly synthetic FixtureAdapter exists. Its bounded mapper requires exact pre/post file hashes, then either reports file-level mapping or verifies an exact diff operation/range. Missing data, staged targets, renames, later edits/moves/undo and range disagreement are unmapped/ambiguous. Agent/model names remain independently optional. Internal fixture metadata can round-trip for tests, but there is no event-ingestion API and fixture evidence cannot yield recorded_ai or mixed_recorded attribution. Real adapter investigation/configuration belongs to 7B with explicit opt-in. See the [decision](decisions/0010-snapshot-source-labels.md) and [7A guide](stage-7a.md).

## Current implementation: 7B.1 capability inspection

Two new authenticated operations expose a static dated Codex assessment and a registered-root hook-example inspector. The assessment records its reviewed CLI/schema version and explicitly reports no runtime detection, verified support or enabled capture. The inspector validates a narrow metadata subset, requires exact canonical cwd binding, hashes session/invocation identifiers and scans at most 20 canonical Python patch-header hints from a 16 KiB command. It does not resolve candidate paths, read candidate source or infer operations from shell commands. Unknown extra fields are discarded and all responses retain unknown source attribution.

```mermaid
flowchart LR
    Client["Dashboard or CLI supplied example"] --> Auth["Token or origin and CSRF"]
    Auth --> Root["Registered root identity and cwd match"]
    Root --> Inspect["Bounded metadata and header inspection"]
    Inspect --> Response["Hints and hashes, never verified capture"]
    Static["Dated built-in capability assessment"] --> Read["Dashboard / CLI / native read-only document"]
    Response -. no write .-> Store[("Existing provenance storage stays unchanged")]
```

No raw input/event/job/setting is persisted, and there is no enable/disable or ingestion operation. Schema 7 and the fixture-only store guard remain. The dashboard invalidates obsolete inspection requests and clears raw examples after success; the native client verifies that the assessment cannot silently claim supported/enabled capture. Current sources and local versioned exports are documented in the [investigation](codex-capability-investigation.md). Real capture/configuration validation is 7B.2, subject to explicit opt-in; see the [decision](decisions/0011-codex-capability-inspection.md) and [walkthrough](stage-7b-1.md).

## 7B.2 preparation: isolated validation lab

The separate `codetrace-codex-lab` entry point has no backend connection. Preparing a lab creates a fresh private temporary directory outside existing Git workspaces, one synthetic sample.py, a workspace identity manifest, a bounded metadata SQLite database and an inactive hook proposal. It does not create .codex/hooks.json. Active configuration and a real Codex session require a reviewed proposal, explicit opt-in and normal hook trust.

```mermaid
flowchart LR
    Prepare["Prepare disposable lab"] --> Proposal["Inactive hook proposal"]
    Proposal -. "Owner approval and Codex trust" .-> Hooks["Pre/post callbacks"]
    Hooks --> Bound["Validate metadata and exact workspace"]
    Bound --> Watch["Hash only synthetic sample.py"]
    Watch --> Store["Private bounded lab metadata"]
    Store --> Report["Pairs, omissions and unknown attribution"]
    Raw["Raw command, output and source"] --> Discard["Discard after processing"]
```

Callbacks are synchronous with a five-second proposed timeout, emit no decisions/context and fail open for handled collection errors. SQLite transactions serialize at most 100 observations and fixed diagnostic counts. Reads use no-follow/nonblocking descriptors, regular/single-link checks, size/UTF-8 bounds, workspace identity and before/after file identity checks. Shell/MCP commands are not parsed or executed: every accepted callback samples the same one-file watch target. A missing callback, duplicate, reorder, tool/model disagreement or overlap remains incomplete/ambiguous; a changed hash does not establish tool success or authorship.

No production event-store guard, source-label resolution, job/index pipeline, HTTP route or client behavior changes. This tool prepares evidence collection; it cannot mark live validation complete or promote itself to a supported adapter. See the [decision](decisions/0012-isolated-codex-validation-lab.md) and [7B.2 guide](stage-7b-2.md).

## Current implementation: 7C.1 saved-run comparison

An authenticated read endpoint delegates to ComparisonService, loading both completed runs and at most 100 findings per run in one SQLite read transaction. Deletion/retention races yield a coherent historical read or an unavailable run, never two separately fetched generations. Distinct IDs and the same repository registration are required; no filesystem, Git, provenance-label or model call is made. The response includes both immutable original runs, so their scopes, hashes, policy, requested/effective context, skips, completion freshness and provider/model metadata remain inspectable.

Stored finding fingerprints include snapshot identity. The comparison therefore uses a separate versioned exact tuple: rule/version/path/side/start/end/category/severity and casefolded whitespace-collapsed title. IDs, stored fingerprints, prose/evidence/actions, feedback and reviewer model are excluded. One-to-one keys persist; keys present on one side are candidate additions/resolutions; duplicates on either side remain ambiguous. No line movement, rename or semantic matching is attempted. Counts describe groups and original finding totals, not measured quality or authorship.

```mermaid
flowchart TD
    Read["Read both completed runs in one transaction"] --> Check["Same registration and bounded compatible results"]
    Check --> Inputs["Disclose saved input and configuration differences"]
    Check --> Keys["Versioned exact candidate keys"]
    Keys --> Ambiguous["Duplicate keys stay ambiguous"]
    Keys --> Groups["Added, resolved and persisting candidates"]
    Inputs --> Output["Bounded ephemeral API or CLI response"]
    Ambiguous --> Output
    Groups --> Output
```

No comparison is persisted and schema 7 is unchanged. Oversized/incompatible results fail without partial counts. Source quoted in retained model findings may appear in the response, just as in original job reads. Evidence is historical and requires the existing scope/hash checks before opening current source. Dashboard/native comparison controls and finding filters are implemented in 7C.2 below. Live Codex validation remains separately pending; see the [decision](decisions/0013-historical-candidate-comparison.md) and [guide](stage-7c-1.md).

## Current implementation: 7C.2 comparison consumers

Both clients retain explicit baseline/candidate UUIDs in connected memory independently of selected history rows/pages/filters. A comparison is one cancellable authenticated GET, validated against requested roles/repository, completed results, bounded unique finding references, group cardinalities and full counts. Clients consume the backend's matching policy; they do not reimplement matching or persist comparison state. Superseded requests, disconnects and workspace/repository changes cannot populate a later view.

Finding severity/category/rule/literal-path filters apply to saved findings only. A group remains visible when any member matches, keeping all members and unfiltered totals. Single-review filters leave persisted results and ratings intact. Explicit history refresh and local history mutations invalidate comparison results; external changes require another read. Native confirmed history deletion also resets selected-review/comparison IDs; ordinary refresh and retention changes retain pins. Native plain-text documents and React text rendering keep model/source prose inert.

```mermaid
sequenceDiagram
    participant User
    participant Client as Dashboard or VS Code
    participant API as Local API
    User->>Client: Pin baseline and candidate IDs
    Client->>API: GET retained comparison
    API-->>Client: Original runs, groups, totals and limits
    Client->>Client: Validate identities and references
    User->>Client: Filter displayed findings and groups
    Client->>Client: Keep complete totals and whole groups
    User->>Client: Open evidence for one original finding
    Client->>API: GET retained original job
    Client->>API: GET diff with original scope, hash and all paths
    alt Original evidence still matches
        API-->>Client: Bounded escaped source
    else Source changed or job removed
        API-->>Client: Safe stale or missing error
    end
```

Evidence checks remain separate from comparison. The client rechecks retained identity/finding fingerprint before requesting the original scope/hash/all selected untracked paths, then validates location/path and suppresses obsolete responses. Stale source clears/refuses the source view while historical comparison remains; deleted history invalidates the report. Open editor documents remain independent copies. See [decision 0014](decisions/0014-comparison-client-state.md) and the [7C.2 guide](stage-7c-2.md).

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

The target diagram includes the implemented API/registry/dashboard/editor, review-job worker, and PY001 check, plus planned real adapter and queued/dashboard evaluation components. Offline fixture evaluation is implemented separately in 8A.1. One explicitly started backend serves both clients. Initially one in-process worker will run review jobs across registered repositories; an external queue or deployed worker is not required. Polling exposes job progress. Job status (`queued`, `running`, `completed`, `failed`, `cancelled`, `interrupted`) stays separate from the running review stage. Idempotency, cancellation, retry relationships, and interrupted-job recovery are persisted.

The backend binds to `127.0.0.1` on a configurable port. A restrictive local token file authenticates non-browser requests. The dashboard is served from the same origin and exchanges the entered token for an HTTP-only, same-site cookie; state-changing requests require origin checks and CSRF protection. Tokens never belong in URLs, logs, or browser storage. Unauthenticated health exposes minimal readiness only; detailed health is authenticated. No wildcard CORS or arbitrary unregistered review paths are accepted.

SQLite holds registrations, active selection, review jobs/findings, feedback/retention and schema-6 file/symbol/identifier/index-job metadata and review-context references. Schema 7 adds provenance labels/fixture evidence; comparisons are transient, while future migrations add evaluation datasets/runs. Canonical roots stay local; source references use repository-relative paths. Full source, diffs, prompts, and transcripts are not retained by default. Future finding excerpts and metadata still require disclosure and deletion controls.

The dashboard will cover repository management, scoped diffs, jobs/findings, history/comparison, provenance, evaluation, and settings/data. Clients use the same typed contract and backend validation; neither reproduces review or attribution business logic. Indexing is incremental and bounded; related code is labelled as candidate context with selection reasons. A first review must not require whole-repository indexing.

## Migration checkpoints

1. **2A–2B complete:** the backend, CLI, API/authentication, migrations, and repository registry exist. The backend reuses the engine package.
2. **3A complete:** `dashboard/` provides the same-origin authentication/repository/change workflow.
3. **3B complete:** the extension uses HTTP with canonical-root matching, source preconditions, private token-file checks, version/restart diagnostics, and local navigation validation. No Python launcher or stdio path remains in the extension; the backend lifecycle is independent.
4. **4A complete:** persistent jobs, lifecycle/recovery, one deterministic AST rule, safe findings and CLI/API are implemented. **4B complete:** shared review controls, findings, and checked evidence in both clients complete the first end-to-end review milestone. **4C complete:** filtered history, feedback, opt-in retention and confirmed finished-history deletion. **5A complete:** optional CLI/API local provider with bounded validation. **5B complete:** provider controls in both clients and a documented real-model sample. **6A complete:** incremental Python index jobs, API/CLI and dashboard metadata. **6B complete:** search, checked source and optional AST/related review context. **7A complete:** explicit source labels, evidence views and fixture contracts. **7B.1 complete:** dated Codex capability assessment and noncapturing example inspector. **7B.2 preparation implemented:** isolated validation lab; live activation and capture validation await configuration opt-in.

Framework choices and API schemas are recorded in 2A after checking official documentation. The backend and React/TypeScript/Vite dashboard are implemented. **7C.1–7C.2** add saved-run comparison through API/CLI and both clients, including view-only finding filters and original-evidence guards. 8A.1 adds the offline evaluation CLI described below, calling shared services directly without the running API. 8A.2 adds persistent evaluation jobs described below. 8A.3 adds dashboard/model controls and human judgments; 8B adds same-case evaluation comparisons. Real agent capture remains pending validation.

These boundaries reduce accidental path escape and execution through common Git integrations; they do not make trusted local tooling into a sandbox. Concurrent filesystem changes remain a limitation.

References: [VS Code tree views](https://code.visualstudio.com/api/extension-guides/tree-view), [workspace trust](https://code.visualstudio.com/api/extension-guides/workspace-trust), and [Git diff](https://git-scm.com/docs/git-diff).


## Current implementation: 8A.1 offline evaluation foundation

The evaluation package loads only named bundled, versioned synthetic datasets through a strict bounded schema. Labels, source pairs, evidence anchors and split assignments are covered by the dataset SHA-256. Metadata inspection omits source. The default development split keeps designated held-out cases separate; labels remain visibly implementation-authored drafts, with no independent blind-benchmark claim.

The CLI dispatches before service discovery/authentication. A shared synchronous runner materializes each case inside a fresh private temporary Git repository, stages its synthetic before state and reads the changed worktree through the production reader. Added files use intent-to-add, so actual Git rename/deletion metadata is exercised without commits. No existing repository, service database, model or agent is contacted. Repository code is parsed, never executed. Temporary repositories are removed after each case.

```mermaid
sequenceDiagram
    participant CLI as Offline CLI
    participant Dataset as Bundled dataset loader
    participant Runner as Evaluation runner
    participant Review as Shared Git reader and PY001
    participant Score as Versioned scorer
    CLI->>Dataset: Load named dataset and explicit split
    Dataset-->>CLI: Validated cases, draft labels and content hash
    CLI->>Runner: Run without service discovery or token
    loop Selected cases
        Runner->>Review: Collect disposable before/after saved snapshot
        Review-->>Runner: Validated findings and coverage limitations
        Runner->>Score: Match exact rule and evidence anchors
        Score-->>Runner: One-to-one matches, duplicates, partials and misses
    end
    Runner-->>CLI: Metrics and per-case bounded report
    CLI->>CLI: Optional exclusive private JSON export
```

Scoring uses exact rule/version/path/after-range identity, separately versioned from historical run comparison. One issue can receive one credit; duplicates and partial matches are false positives. Unsupported known issues and unfinished cases remain in recall denominators; ambiguous cases are visible but unscored. Locations require valid after-side changed evidence. Aggregate rates have explicit denominators and null when undefined. Failure/completion/skips/no-checks are distinct, and provenance metrics are unevaluated.

The runner accepts cooperative cancellation/deadline checks for reuse by the later worker. It records safe per-case errors, continues independent cases when possible and preserves not-run cases after cancellation/deadline. JSON exports exclude raw source/diffs and are 4 MiB bounded with exclusive 0600 creation. No dataset/run table or HTTP route is added yet. See [decision 0015](decisions/0015-evaluation-foundation.md), the [protocol](evaluation.md) and [walkthrough](stage-8a-1.md).


## Current implementation: 8A.2 persistent evaluation service

Schema 8 adds immutable dataset manifests keyed by content SHA-256 and evaluation job rows. First submission atomically inserts the source-free manifest and queued job; reads never register a dataset as a side effect. Manifests contain original labels, anchors, counts and options, while before/after source stays in the bundled package. Completed reports share the job UUID and remain inspectable after restart or package changes. The installed-bundle catalog and historical job manifest have distinct meanings.

ReviewWorker claims evaluations only when they are next in the same transactional global FIFO used by reviews/indexes. All three families share active/pending/total capacity. EvaluationExecutor checks the pinned dataset hash/version and backend/matching-policy version, then calls the existing runner in a thread with cooperative cancellation and a per-case progress callback. SQLite transactions record progress and atomically commit the final typed report/status. The HTTP event loop remains available for inspection and cancellation.

```mermaid
sequenceDiagram
    participant Client as CLI or API client
    participant API as Evaluation service
    participant DB as SQLite jobs and manifests
    participant Worker as Shared FIFO worker
    participant Runner as Existing fixture runner
    Client->>API: Submit dataset, split, bounds and idempotency key
    API->>DB: Atomically pin manifest and queue job
    API-->>Client: 202 and stable evaluation UUID
    Worker->>DB: Claim globally oldest queued work
    Worker->>Runner: Verify pinned inputs and run synthetic cases
    Runner->>DB: Record attempted-case progress
    Runner-->>Worker: Validated report with complete denominators
    Worker->>DB: Commit result and terminal status atomically
    Client->>API: Inspect retained job and report
    API-->>Client: Original manifest, lifecycle and metrics
```

Queued evaluations survive restart; formerly running work becomes interrupted (or cancelled when already requested). Graceful shutdown interrupts active work and preserves the queue. Explicit retry retains the dataset hash, creates a new ID and records its parent. Cancellation wins over a late successful commit. Timeout/case-failure reports retain partial outcomes and misses; invalid or oversized reports are discarded. The response budget includes pinned metadata and the report, so a completed result can be retrieved within the 4 MiB bound.

Finished evaluation deletion removes the report/key, nulls child retry links and removes an unreferenced manifest. Evaluation state is independent of repository cascades and review retention. The CLI keeps offline run/dataset commands and adds authenticated service commands without launching a backend implicitly. Public API schemas are regenerated into the shared TypeScript contract; no new dashboard/native evaluation UI is added in this checkpoint. See [decision 0016](decisions/0016-persistent-evaluations.md) and the [8A.2 guide](stage-8a-2.md).

## Dashboard/model evaluation and human decisions (8A.3)

The global Evaluations workspace uses the same session/CSRF API without repository registration. Catalog/history/detail reads are cancellable; selected evaluation and case pins survive history changes and judgment refresh. Mutations are explicit; a lost submission response reuses its request key only when retried with the same configuration. Local-model readiness controls are shared with review controls. Report/source/model text is rendered escaped, and source evidence loads separately from retained results.

```mermaid
flowchart TD
    UI["Dashboard or model-configured CLI"] --> API["EvaluationService: options and dataset pin"]
    API --> Worker["Shared single worker and durable FIFO"]
    Worker --> Runner["Synthetic per-case workspace"]
    Runner --> PY001["Deterministic exact proxy"]
    Runner --> Selector["Production context selector"]
    Selector --> Index["Disposable index for related mode"]
    Selector --> Provider["Explicit LocalModelProvider"]
    Provider --> Runtime["Loopback installed-model runtime"]
    PY001 --> Report["Immutable report in evaluation_jobs"]
    Provider --> Report
    Report --> Read["Hash-pinned synthetic source inspection"]
    Read --> Human["Revision-checked case decisions"]
    Human --> Judgments[("evaluation_judgments")]
    Judgments --> Quality["Human metrics only when all eligible cases are decided"]
```

The model runner calls the production provider, output validator and context selector. Related mode builds/indexes only tracked files in that synthetic case through production IndexBuilder/IndexStore/ReviewContext in a disposable database; it does not touch registered repositories or the persistent index queue. Raw source is never executed or retained in reports. Requested/effective context and observed model/digest/runtime metadata are recorded per case; identity drift stops later cases. Case subsets are pinned in options/configuration, with selected denominators separate from whole-corpus metadata.

Model automatic quality counts/rates stay null. Separate human issue assignments require every original finding once, one credit per expected issue, explicit inspection/confirmation of empty cases and no unresolved uncertainty before publishing quality rates. Ambiguous cases remain excluded; failed/unfinished runs cannot yield judged quality metrics. Judgments never alter the original report. Schema 9 adds revision-checked current decisions with clear tombstones and evaluation deletion cascade; source inspection reads only a matching installed asset. See [decision 0017](decisions/0017-model-evaluation-judgments.md).

## Evaluation comparison and hardening (8B)

`GET /api/v1/evaluations/compare` and `evaluations compare` reuse retained evaluation reports and current judgment state. `EvaluationStore.read(connection, id)` lets the comparison service load both runs and decisions through one caller-owned read transaction; ordinary detail GETs use the same reader. Concurrent deletion or judgment edits become visible to the next read. No comparison job/table, source collection or inference is added.

```mermaid
flowchart LR
    Clients["Dashboard pins or CLI UUIDs"] --> Endpoint["Authenticated evaluation comparison"]
    Endpoint --> Snapshot["One SQLite transaction"]
    Snapshot --> Reports[("Pinned manifests and original reports")]
    Snapshot --> Decisions[("Current judgment revisions")]
    Reports --> Validate["Typed identity, assignment and input alignment"]
    Decisions --> Validate
    Validate --> Metrics["Structural differences and eligible same-method quality deltas"]
    Metrics --> Output["Bounded transient comparison"]
```

The service rejects mismatched dataset manifests/selections/available snapshots/reader limits, invalid exact-score cardinalities/anchors and inconsistent finding identities. It projects compact metadata rather than returning duplicated findings/prompts/source. Structural metrics retain all selected cases, including failed/not-run outcomes. Completed deterministic proxies can compare to the same proxy; fully judged model runs compare under their human-assignment method. Mixed methods or pending/uncertain decisions produce no quality deltas. Single-run timing and environment differences remain observational.

The dashboard keeps baseline/candidate pins in memory across history browsing and view filters. Explicit refresh and local mutations invalidate the report; reads are abortable and late responses ignored. Opening a side loads its original evaluation, whose source inspection still verifies the pinned installed bundle. Export records the current comparison/revisions independently of later deletion. Backend 0.17.0 retains API 1/schema 9; the new dashboard requires evaluation_comparison capability. See [decision 0018](decisions/0018-evaluation-comparisons.md) and the [8B guide](stage-8b.md).

## 1.0.0 release assembly

One foreground backend still owns lifecycle and serves the production dashboard. No launcher daemon, container, remote queue or model installer is added. Dashboard theme is page-local state; native editor colors follow VS Code. Vite emits installed React/React DOM/scheduler licenses with the static assets. The release builder checks aligned application versions and generates checksummed local artifacts; source reproducibility is distinct from byte-for-byte reproducible archives.

```mermaid
flowchart LR
    Source["Locked source and dependencies"] --> Checks["Unit / integration / browser / native checks"]
    Checks --> Dashboard["Vite assets and dependency licenses"]
    Dashboard --> Wheel["Backend wheel and sdist"]
    Source --> Engine["Git-reader wheel and sdist"]
    Source --> VSIX["Client-only VSIX"]
    Wheel --> Bundle["Private local release directory"]
    Engine --> Bundle
    VSIX --> Bundle
    Bundle --> Manifest["Constraints, notices, install guide, SHA-256"]
    Manifest --> Owner["Owner reviews and chooses publication"]
```

Fresh installs use both project wheels with locked third-party constraints. Upgrade tests use committed old code and a separate new environment against disposable state; no project commit is created. The [release record](release.md) distinguishes local evidence from hosted/platform coverage.
