# CodeTrace

A local-first code intelligence and AI review platform for Python repositories, under development.

**Available now:** review saved Python changes from a browser dashboard, VS Code, or CLI through one authenticated local backend. Register trusted repositories, inspect separate staged/unstaged scopes, run the deterministic PY001 check, track/cancel/retry jobs, filter and page persisted history, rate findings, manage retention/deletion, and navigate to fingerprint-checked evidence. Jobs and finding IDs survive service restart. Optional local-model review is available in all three clients, with explicit installed-model selection, bounded context and independently validated output. Incremental indexing, filename/symbol/identifier search, checked source excerpts, and explainable AST/related context are available. Preview context without a model, then explicitly select it for local-model reviews. Explicit snapshot-bound human/AI self-report labels and evidence views are available. A dated Codex capability assessment and metadata-only hook-example inspection are available. Compare completed saved runs in the dashboard, VS Code or CLI with disclosed matching limits. Filter findings by severity, category, rule and path without changing saved results or comparison totals. An offline deterministic evaluation CLI runs a versioned 24-case synthetic dataset and reports exact rule/anchor scores, misses, skips and execution failures. Persistent evaluations are available in the dashboard, API and CLI, with explicit local-model/context controls, bounded case subsets, source inspection and revision-checked human issue assignments. Model quality stays unscored until judgments are complete. Compare saved evaluations with explicit scoring-method, case-selection and coverage limits. Live agent capture remains pending opt-in validation.

The platform will let a developer register trusted local repositories, review saved changes, inspect evidence and shared history from a dashboard or editor, and run reproducible evaluations. Deterministic checks will work without a model; optional AI review will use an explicitly configured local runtime. Source attribution will report recorded evidence or user labels, with unknown as the default.

## Try deterministic review

Checkpoints 4A–4B provide the first automated check, **PY001**, for a newly introduced bare `except: pass` in changed Python code. It runs locally without a model and produces a persisted warning with a validated after-side location. The same persisted review is available in the dashboard, VS Code, and CLI.

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage4b-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage4b
```

Open **http://127.0.0.1:8765/**, connect with the private token from the printed file path, and register `/tmp/codetrace-stage4b-demo` with explicit trust. Select **Review unstaged snapshot → Start deterministic review**. Open the PY001 finding's evidence at `quantities.py:4–5`.

Open that demo root in VS Code with CodeTrace installed. Configure the same Service URL and absolute Token File path. Run **CodeTrace: Open Review by ID** with the dashboard's Job ID to see the same finding. **Start Deterministic Review** also submits from VS Code. Follow the [4B walkthrough](docs/stage-4b.md) for installation, stale evidence, cancellation, retry, and restart checks.

The equivalent CLI flow, in a second terminal, uses the returned UUIDs:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage4b-demo --trust --name ReviewDemo --data-dir /tmp/codetrace-stage4b
repo_id='<returned repository UUID>'
backend/.venv/bin/codetrace-server reviews start "$repo_id" --scope unstaged --idempotency-key demo-review-001 --data-dir /tmp/codetrace-stage4b
job_id='<returned job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$job_id" --data-dir /tmp/codetrace-stage4b
```

Expect a PY001 warning at `quantities.py:4–5`. Results include scope/fingerprint, validated evidence locations, skips/parse failures, counts/limitations, and finish-time staleness. No findings means only that these checks found none; no-checks cases are explicit. Source attribution remains unknown. The [4A walkthrough](docs/stage-4a.md) includes copyable commands, cancellation/retry, restart, and expected outcomes.

```mermaid
sequenceDiagram
    participant CLI
    participant API as Local API
    participant DB as SQLite jobs and findings
    participant Worker as One review worker
    participant Reader as Bounded Git reader
    CLI->>API: Submit scope and optional idempotency key
    API->>Reader: Capture saved-input fingerprint
    API->>DB: Commit queued job metadata
    API-->>CLI: 202 and stable job ID
    Worker->>DB: Claim running job
    Worker->>Reader: Recollect with fingerprint precondition
    Worker->>Worker: Run PY001 and validate locations
    Worker->>Reader: Recheck finish-time staleness
    Worker->>DB: Commit result and findings atomically
    CLI->>API: Poll job detail
    API-->>CLI: Status, findings, skips, and limitations
```

Queued work survives restart; running work becomes interrupted and requires explicit retry. Cancellation is cooperative. Full source/diffs are not stored; job metadata and static finding text/locations are. Removing a registration cascades its reviews. Backend 0.5.0 upgrades schema 1 to 2 with a private pre-migration backup; stop the old service before setup/restart. See [database operations](docs/database.md).

```mermaid
sequenceDiagram
    participant Browser as Dashboard
    participant API as Shared local backend
    participant DB as SQLite jobs and findings
    participant Editor as VS Code
    Browser->>API: Submit scope, fingerprint, idempotency key
    API->>DB: Persist job before dispatch
    API-->>Browser: Job UUID
    Browser->>API: Poll selected job
    API->>DB: Store validated deterministic findings
    API-->>Browser: Status, result, finding UUIDs
    Editor->>API: Open the same job UUID
    API-->>Editor: The same persisted result and finding UUIDs
    Editor->>API: Fetch scope with stored fingerprint and paths
    alt Inputs still match
        API-->>Editor: Ephemeral source for validated evidence
    else Inputs changed
        API-->>Editor: Stale error and preserved historical finding
    end
```

## Manage review history

Checkpoint **4C** completes Stage 4. In **Reviews**, filter history by status, scope and created time; use Next/Previous for older runs. Finding cards offer **Useful / Not useful / Unresolved** feedback, stored separately from original results. Expand **History storage and retention** for the local-data disclosure, confirmed deletion, and global opt-in automatic retention. Pending jobs are preserved.

VS Code provides the same data through **Filter Review History**, **Rate Finding**, **Delete Selected Review**, **Clear Finished Review History**, and **Configure Global Review Retention**. Completed run IDs/results and ratings persist across restart. Feedback is a usefulness signal; source attribution remains unknown.

Backend **0.6.0** upgrades schema 1/2 to **3** with a private pre-migration backup. Stop your old service before setup/restart. Automatic retention starts disabled; enabling age/count limits authorises deletion of finished history globally. Backups and open documents are independent. Follow the [4C testing walkthrough](docs/stage-4c.md) for the demo, upgrade, new controls and CLI commands.

```mermaid
flowchart TD
    Clients["Dashboard / VS Code / CLI"] --> API["Authenticated local API"]
    API --> History["Filtered history pages"]
    API --> Rating["Explicit usefulness rating"]
    Rating --> Feedback[("Separate feedback row")]
    API --> Policy["Opt-in global retention"]
    Policy --> Maintenance["Startup / periodic / manual prune"]
    API --> Delete["Confirmed finished-history deletion"]
    Maintenance --> Guard{"Terminal job?"}
    Delete --> Guard
    Guard -->|No| Keep["Preserve queued / running work"]
    Guard -->|Yes| Cascade["Delete job, findings, feedback and key"]
    Cascade --> Preserve["Keep registrations, source and Git files"]
```

## Optional local-model review

**Stage 5 is implemented.** Choose the default offline deterministic reviewer or an explicitly selected local model. The dashboard lists installed models after local-only confirmation and requires a selected-model readiness check. VS Code provides **CodeTrace: Start Local Model Review**, with runtime, confirmation, model and scope prompts. CLI/API use the same persistent jobs, safe failure states and validated evidence. No provider fallback occurs.

Backend **0.15.0**, API **1**, schema **8**; dashboard **0.9.0**, extension **0.9.0**. Schema upgrades preserve history with a private backup; 0.14.0 → 0.15.0 adds evaluation tables with a private pre-migration backup. CodeTrace does not install, download or choose a model. Follow the [5B setup and testing walkthrough](docs/stage-5b.md) to connect your separately installed Ollama and use both-client controls. The [5A walkthrough](docs/stage-5a.md) documents the provider/CLI contract.

An initial **Qwen2.5-Coder 7B** sample on an M4/24 GB Mac completed four tiny reviews in about **8–10 seconds** each. It identified intended issues but also produced a false positive and misleading categories. See the [configuration, exact examples and manual judgment](docs/model-verification.md). Suggestions require review; this sample is not an accuracy benchmark.
```mermaid
flowchart TD
    Submit["Explicit provider + saved scope"] --> Choice{"Provider"}
    Choice -->|Default| Rules["Offline deterministic checks"]
    Choice -->|Local model| Context["Selected bounded review context"]
    Context --> Ready["Inspect exact local runtime and installed model"]
    Ready --> Model["Non-streaming structured chat"]
    Model --> Validate{"Schema and supplied evidence valid?"}
    Validate -->|Once only| Retry["Fixed correction within original deadline"]
    Retry --> Model
    Validate -->|No retries left| Fail["Persist safe failure, no partial result"]
    Validate -->|Yes| Persist["Persist validated suggestions and metadata"]
    Rules --> Persist
```

## Inspect Python structure

Checkpoint **6A** adds explicit saved-file indexing in **Repository → Index**, with progress, cancel/retry, paged file metadata and confirmed clearing. It extracts functions/classes, imports and candidate call names; unchanged hashes reuse cached metadata. Full source is not stored, and reviews remain usable without an index. **6B completes Stage 6** with search, checked source, and optional review context. Current versions: backend **0.15.0/API 1/schema 8**, dashboard/extension **0.9.0**.

```sh
backend/.venv/bin/codetrace-server index start "$repo_id" --data-dir /tmp/codetrace-stage6a
index_job_id='<returned index job UUID>'
backend/.venv/bin/codetrace-server index wait "$index_job_id" --data-dir /tmp/codetrace-stage6a
backend/.venv/bin/codetrace-server index file "$repo_id" orders.py --data-dir /tmp/codetrace-stage6a
```

Use a repository UUID registered with that service. The [6A setup/testing walkthrough](docs/stage-6a.md) gives the runnable demo, expected first/unchanged refresh counts, explicit untracked selection, bounds, parse failures, recovery and deletion. Syntax metadata is historical; candidate calls are not resolved dependencies. The [6B testing walkthrough](docs/stage-6b.md) covers search and context preview, including a model-free demo and VS Code commands.

```mermaid
flowchart TD
    Request["Explicit index refresh"] --> Queue["Shared FIFO review and index worker"]
    Queue --> Read["Bounded saved Python files"]
    Read --> Hash{"Content hash and extractor unchanged?"}
    Hash -->|Yes| Reuse["Reuse metadata"]
    Hash -->|No| Parse["Parse AST in memory"]
    Reuse --> Check["Recheck inputs and root identity"]
    Parse --> Check
    Check -->|Valid| Publish["Atomically publish file and symbol metadata"]
    Check -->|Changed or cancelled| Keep["Keep previous completed generation"]
    Publish --> Clients["Dashboard and CLI metadata inspection"]
```

## Search and inspect review context

In **Index**, search by filename, definition name or Python identifier. Results show selection reasons and historical hashes; opening source checks the current generation, file policy and saved-content hash. **CodeTrace: Search Indexed Code** offers the same checked source in a read-only VS Code document.

In **Reviews**, choose **Diff only**, **Diff + AST** or **Related code**, then **Preview review context**. Preview requires no model and shows supplied excerpts, reasons, bounds and omissions. AST context uses the selected snapshot, including staged content. Related mode adds a few checked tracked worktree candidates from the index. A missing/stale index degrades visibly; it never blocks a first diff/AST review. The chosen mode applies to local-model reviews; PY001 remains independent.

```mermaid
flowchart TD
    Scope["Saved review snapshot"] --> Diff["Bounded changed-line context"]
    Diff --> Mode{"Explicit context mode"}
    Mode -->|Diff only| Budget["One shared byte budget"]
    Mode -->|AST or related| AST["Enclosing definitions and imports from snapshot"]
    AST --> Budget
    AST -->|Related requested| Search["Rank indexed names and identifiers"]
    Search --> Fresh["Check generation, tracked policy and current hash"]
    Fresh --> Budget
    Budget --> Preview["Offline preview: excerpts, reasons and omissions"]
    Budget --> Model["Explicit local-model review"]
    Model --> Evidence["Validate findings against supplied changed lines"]
    Model --> History["Retain context references, no raw prompt or source"]
```

Refresh older indexes after upgrading to populate identifier terms. Search is bounded metadata retrieval with heuristic scores; candidate relationships do not resolve Python dependencies. Related source is context, and cannot be used as a finding location. Model suggestions can still be wrong. See the [API reference](docs/api.md) for all **54 operations** and [6B guide](docs/stage-6b.md) for commands and expected results.

## Label the source of a change

Checkpoint **7A** adds **Provenance** in the dashboard and **Show Source Labels / Label Saved Change / Remove Source Label** in VS Code. Labels apply to an exact staged, unstaged or explicitly selected untracked snapshot, covering a file's changed after-side lines or a bounded range. Human and AI-assisted labels are explicit self-reports; no agent or model is inferred. Evidence drill-down shows label IDs, hashes, ranges and timestamps. Review finding labels are inspected separately from the original persisted result and reviewing model.

Overlapping contradictory labels stay unknown. Partial coverage and mixed self-reports are disclosed; changed snapshots require refresh. Historical labels survive independently of review retention/index clearing and can be deleted explicitly. There is no authorship percentage. The neutral adapter contract and exact-snapshot/hunk mapper are fixture-tested; **no real agent adapter or hook is enabled**. Follow the [7A testing walkthrough](docs/stage-7a.md).

```mermaid
flowchart TD
    Snapshot["Collect exact saved scope"] --> Evidence["Look up matching labels and evidence"]
    User["Explicit human / AI-assisted self-report"] --> Bind["Validate fingerprint, path and changed range"]
    Bind --> Labels[("Private snapshot-bound labels")]
    Labels --> Evidence
    Evidence --> Resolve{"Coverage consistent?"}
    Resolve -->|Complete single label kind| Label["Show user-labelled source"]
    Resolve -->|Missing, partial or conflicting| Unknown["Show unknown with reasons"]
    Evidence --> Inspect["Both-client evidence drill-down"]
    Fixture["Synthetic event contract and mapping tests"] -. no authorship claim .-> Inspect
```

## Inspect Codex integration capabilities

Checkpoint **7B.1** adds **Provenance adapter support** in the dashboard and **CodeTrace: Inspect Provenance Adapter Support** in VS Code. The dated assessment records the CLI schema version reviewed and coverage gaps; the backend does not detect or contact your installed Codex. Capture remains unsupported and disabled.

The dashboard/CLI can inspect an explicit synthetic hook example. It returns unverified patch-header hints, supplied model metadata and hashed identifiers, then discards the raw input. Recognizing a format does not prove a successful edit or authorship. No event, label, job, hook or capture setting is created. No Codex/model installation is needed to try it. Follow the [7B.1 walkthrough](docs/stage-7b-1.md) and [capability investigation](docs/codex-capability-investigation.md).

```mermaid
flowchart LR
    Sources["Official docs and local versioned schema"] --> Assessment["Dated adapter assessment"]
    Example["Explicit supplied hook example"] --> Inspect["Bounded metadata inspector"]
    Inspect --> Hints["Unverified path hints and hashed IDs"]
    Inspect --> Unknown["Attribution stays unknown"]
    Assessment --> Clients["Dashboard / CLI / VS Code"]
    Live["Live pre/post capture validation"] -. later opt-in .-> Adapter["Future supported adapter"]
```

**7B.2 preparation** adds `codetrace-codex-lab`, a disposable one-file validation tool. `prepare` creates an inactive hook proposal outside existing Git workspaces; `collect` retains bounded file hashes and correlation metadata; `report` exposes missing, duplicate, reordered or overlapping observations. Nothing is imported into the backend. The [7B.2 guide](docs/stage-7b-2.md) describes the exact recording method, proposed configuration and scoped cleanup. **Live validation is pending explicit configuration approval and normal Codex hook trust.** Recorded file/line attribution is not claimed.

## Compare saved review runs

Checkpoint **7C.1** adds an authenticated API and CLI comparison of two completed runs from the same repository registration:

```sh
backend/.venv/bin/codetrace-server jobs compare '<baseline UUID>' '<candidate UUID>' --data-dir /tmp/codetrace-demo-state
```

The report includes both historical runs, candidate added/resolved/persisting groups, ambiguous duplicates, and saved input/reviewer/context differences. It reads no current source, invokes no model and persists no comparison. Exact rule/path/range/category/severity and normalized-title matching is deliberately limited: moved lines, renamed files and reworded suggestions do not match. “Resolved” means absent from the candidate result; it does not verify a fix. Counts are not code-quality or authorship scores. **7C.2** adds dashboard baseline/candidate controls and **CodeTrace: Compare Saved Reviews** in VS Code. Pins survive history paging and filters. Filter findings by severity, category, rule or literal path text, and comparison groups by status; the complete comparison counts remain visible. Expand original configuration and coverage before interpreting differences. Evidence actions recheck the retained run and its original scope, fingerprint and full untracked selection; changed source is refused. Cancel or clear a comparison without changing saved jobs.

```mermaid
flowchart LR
    Baseline["Saved baseline run"] --> Read["One authenticated history read"]
    Candidate["Saved candidate run"] --> Read
    Read --> Group["Exact candidate keys, duplicates ambiguous"]
    Read --> Differences["Snapshot, policy and reviewer differences"]
    Group --> Report["Comparison report with matching limits"]
    Differences --> Report
    Report --> Clients["Dashboard / VS Code / CLI"]
    Clients --> Filters["View-only finding filters; keep full totals"]
    Clients --> Evidence["Recheck original retained run and snapshot before source"]
```

Use the [7C.2 walkthrough](docs/stage-7c-2.md) to try both clients without a model; the [7C.1 walkthrough](docs/stage-7c-1.md) covers the API/CLI. Live Codex capture remains disabled; the separate 7B.2 experiment still awaits explicit configuration approval.

## Evaluate the deterministic reviewer

Checkpoint **8A.1** adds an offline CLI using the production Git reader and PY001 pipeline against **24 synthetic changes**: 16 development and 8 designated held-out cases. Each case has before/after content, a draft issue/clean/ambiguous label, rationale and evidence anchors. Cases cover exceptions, validation/boundary/API mistakes, related context, instructions embedded in source, spaces, actual index/worktree rename metadata, deletion, invalid syntax, binary content and reader limits.

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server evaluations datasets
backend/.venv/bin/codetrace-server evaluations dataset python-review-v1
backend/.venv/bin/codetrace-server evaluations run python-review-v1
```

These commands call shared Python evaluation services directly. They need Git and the installed backend, with **no running service, token, registered repository or model**. Development is the default split; choose `--split held_out` or `--split all` explicitly. `--output /absolute/new/evaluation-results.json` creates a private report without overwriting existing files. Review code runs only as analysis: fixture source is never executed.

```mermaid
flowchart LR
    Dataset["Versioned synthetic cases and draft labels"] --> Split["Explicit development or held-out split"]
    Split --> Fixture["Disposable Git indexes and worktrees"]
    Fixture --> Review["Production saved-change reader and PY001"]
    Review --> Match["Exact rule, version, path and range scoring"]
    Dataset --> Match
    Match --> Report["JSON metrics, per-case misses, skips and failures"]
```

The initial all-case run matched **8 of 15 known issues**, missed **7**, and returned **1 false positive** plus **1 unscored ambiguous warning**. These are exact rule/anchor proxy scores against implementation-authored draft labels, not independently judged accuracy or model-quality evidence. The public held-out split is not a blind benchmark. Skipped/unfinished known issues remain misses; ambiguous cases stay outside precision/recall. Provenance metrics are explicitly unevaluated.

Follow the [8A.1 walkthrough](docs/stage-8a-1.md) to run/export results and the [evaluation protocol](docs/evaluation.md) for matching, denominators, label limitations and actual sample results. Persistent evaluation jobs/API are implemented in **8A.2** below; dashboard/model evaluation controls follow in 8A.3.

## Save evaluation jobs and reports

Checkpoint **8A.2** adds persistent deterministic evaluations through the authenticated service. Start the backend explicitly, then enqueue a job without registering a repository or configuring a model:

```sh
backend/.venv/bin/codetrace-server evaluations catalog --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations start python-review-v1 --split all --data-dir /tmp/codetrace-stage8a2
evaluation_id='<returned evaluation UUID>'
backend/.venv/bin/codetrace-server evaluations wait "$evaluation_id" --timeout 60 --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations list --status completed --data-dir /tmp/codetrace-stage8a2
```

The service must be running with that data directory; follow the [8A.2 walkthrough](docs/stage-8a-2.md) for startup, upgrade, cancellation/retry, restart, private export and confirmed deletion. `evaluations run` keeps its existing offline behavior. Service jobs use `start`, `list`, `show`, `wait`, `cancel`, `retry` and `delete`; `catalog` inspects the running service's datasets.

```mermaid
flowchart TD
    Client["Authenticated CLI or API"] --> Submit["Pin dataset hash, evaluator and options"]
    Submit --> Store[("SQLite job and source-free dataset manifest")]
    Store --> Queue["One FIFO: reviews, indexes and evaluations"]
    Queue --> Runner["Shared synthetic fixture runner and scorer"]
    Runner --> Store
    Store --> Result["Progress and saved reports across restart"]
    Result --> Inspect["Inspect, cancel, retry or delete explicitly"]
```

Dataset metadata, progress and reports persist independently of repository registrations and review retention. Queued work survives restart; interrupted work requires explicit retry. A changed dataset/evaluator is disclosed before execution. Complete reports retain the draft-label scoring limits; execution success does not mean perfect recall. This checkpoint adds **8 API operations** and schema **8**, with no new dependency or model/agent call. Dashboard/model controls and human judgments are available in 8A.3 below.

## Evaluate from the dashboard

Stage **8A.3** adds a global **Evaluations** workspace without a repository registration. Select a bundled dataset, split and optional single case, submit offline PY001 or an explicitly checked local model, inspect progress/history/results, cancel/retry, export or confirm deletion. Model context can be diff-only, Python structure or related candidates from an isolated fixture index. Each case records the actual model/digest/runtime and requested/effective context.

```mermaid
flowchart LR
    Dashboard["Dashboard evaluation controls"] --> API["Shared evaluation API and FIFO"]
    API --> Fixtures["Disposable synthetic fixtures"]
    Fixtures --> Report["Saved outcomes and coverage"]
    Report --> Inspect["Inspect original source and draft labels"]
    Inspect --> Judgment["Explicit human issue assignments"]
    Judgment --> Metrics["Quality metrics when judgments are complete"]
```

Automatic PY001 scores remain a draft rule/anchor proxy. Model precision/recall stay null until every eligible completed case has decisive human judgments. A one-case model smoke test is not a full-corpus result; public held-out labels are not an independent benchmark. Provenance remains unevaluated.

Backend **0.16.0/API 1/schema 9**, dashboard **0.10.0**, extension **0.9.0**. Schema-8 upgrade creates a private backup and adds only separate judgment records. See the [8A.3 walkthrough](docs/stage-8a-3.md) for a model-free test, a one-case model CLI example, judgment/deletion behavior and migration details. Cross-run evaluation comparison is available in 8B below.

## Compare evaluation runs

Stage **8B** adds **Compare evaluations** to the dashboard and `evaluations compare BASELINE_UUID CANDIDATE_UUID` to the CLI. Compare the same pinned dataset/labels and selected cases; incompatible subsets are refused. The report shows execution/coverage, timing, original configurations/environments, observed model/context metadata, current judgment revisions and per-case differences. No inference rerun is needed.

```mermaid
flowchart LR
    Pins["Baseline and candidate evaluation IDs"] --> Read["One retained-results and judgments snapshot"]
    Read --> Align["Same dataset and selected cases"]
    Align --> Coverage["Coverage, context and timing differences"]
    Align --> Quality["Quality deltas only for complete results using the same scoring method"]
    Coverage --> Report["Dashboard, CLI and JSON export"]
    Quality --> Report
```

Quality deltas require both completed results and the same scoring policy. A deterministic exact-rule proxy and human model judgments remain separate methods. Pending/uncertain decisions and undefined rates stay unavailable. Delta means candidate minus baseline; no automatic winner, semantic bug/fix verdict or statistically significant timing claim is made.

Backend **0.17.0/API 1/schema 9**, dashboard **0.11.0**, extension **0.9.0**. No new migration/dependency. See the [8B walkthrough](docs/stage-8b.md) for a model-free comparison, export, alignment/refusal rules and hardening evidence. Release-readiness checks follow in Stage 9.

## Architecture roadmap

The diagram shows the **target platform**. The dashboard, API, authentication, repository registry, SQLite metadata, and Git snapshots are implemented. Both clients use the API. Persistent jobs, PY001, optional local-model review, both-client controls and an initial real-model sample are implemented. Stage 6 implements incremental saved-file indexing and bounded, explainable related-context retrieval. Explicit self-report labels and fixture provenance contracts are implemented in 7A. Saved-run comparison and finding filters are implemented in 7C. 8A.1–8A.3 provide offline and persistent evaluations, dashboard controls, optional model/context runs and explicit human judgments. Stage 8B adds same-case evaluation comparisons and focused security/recovery/size checks. Live agent capture remains pending validation.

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

The service is started explicitly, binds only to `127.0.0.1`, and reads only explicitly registered trusted roots. Registration/selection metadata persists locally; source and diff snapshots do not. The extension reads a private token file and matches its trusted workspace to an existing registration; it never starts or stops the service.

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

The CLI reads the private token file automatically. Detailed health shows a ready schema-9 database, registration count, and unconfigured model. `health --public` returns minimal readiness. The [API reference](docs/api.md) includes all endpoint addresses, request bodies, query fields, responses, authentication, errors, and curl examples; the authenticated OpenAPI schema can be imported into a local API tool.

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

`repositories select` switches the shared active selection; `repositories remove` deletes the registration and its stored review jobs/findings without deleting repository files. Stop with `codetrace-server stop` before using `codetrace-server backup`. See the [2B walkthrough](docs/stage-2b.md) for the full restart/removal test and [database operations](docs/database.md) for recovery.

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

Both clients inspect the same backend snapshots. The editor validates workspace trust, the loopback address, the private token file, and the exact canonical registration. It does not register roots or change the dashboard's active selection implicitly.

```mermaid
flowchart TD
    Open["Open Local Review or Refresh Changes"] --> Trust{"Trusted local workspace?"}
    Trust -->|No| Disabled["Show trust or workspace guidance"]
    Trust -->|Yes| Connect["Connect to explicitly started loopback service"]
    Connect --> Auth["Read private token and verify API version"]
    Auth --> Repo{"Exact registered canonical root?"}
    Repo -->|No| Register["Ask user to register through dashboard or CLI"]
    Repo -->|Yes| Scopes["Load separate staged and unstaged metadata"]
    Scopes --> Tree["Change tree, skips, and untracked candidates"]
    Tree --> Select["Select a file and validate local paths"]
    Select --> Diff["Request ephemeral source with fingerprint precondition"]
    Diff -->|Scope changed| Refresh["Require refresh"]
    Diff -->|Snapshot matches| Range["Read-only diff and old/new range navigation"]
```

## Try the VS Code inspector

Requires a running CodeTrace backend, an explicitly registered repository, and VS Code 1.95+. Node.js 22+ is needed to develop/package the extension. Python and Git run in the backend; the extension contains no Python engine.

```sh
sh scripts/setup-dev.sh
```

Follow the [3B walkthrough](docs/stage-3b.md) to start the service, register a demo, and configure the editor. In the Extension Development Host or installed extension, set **CodeTrace: Service URL** to the printed loopback address and **CodeTrace: Token File** to the absolute private `access.token` path. Then run **CodeTrace: Open Local Review**. Multi-root windows ask which registered workspace to inspect.

You get separate staged/index and unstaged/saved groups, explicit untracked inspection, skip reasons, snapshot diffs, and changed-range navigation. Refresh after saving. Use **CodeTrace: Reconnect to Backend** after a service restart, and **CodeTrace: Open Dashboard** for repository management. Closing VS Code leaves the service running.

Defaults are 20 Python files, 512 KiB per file, and 200 KiB of old/new context per scope. Limits and exclusions are now backend registration settings shared by both clients. Unsaved buffers are excluded. Inspection does not execute repository code or modify Git state. The old Python Path, extension exclusion setting, and Restart Engine command are retired.

## Tests

```sh
backend/.venv/bin/ruff check backend scripts/export-openapi.py scripts/create-demo.py dashboard/test/server.py
backend/.venv/bin/ruff format --check backend scripts/export-openapi.py scripts/create-demo.py dashboard/test/server.py
backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix dashboard run api:check
npm --prefix dashboard test
npm --prefix dashboard run build
npm --prefix dashboard exec -- playwright install chromium
npm --prefix dashboard run test:e2e
```

Backend tests use temporary loopback services and synthetic Git repositories for trust/registration, scope correctness, persistence, safe removal, migrations, backup, concurrency, and lifecycle. They never run repository code or commit changes. API tests also cover authentication, safe errors, and request/response bounds.

GitHub Actions pins `macos-15-intel` for all four jobs (six executions including Python 3.11/3.13 matrices). The previous `macos-latest` ARM pool could not acquire runners for five jobs in [run 46669243963](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/46669243963); those jobs never reached checkout/tests. See [CI runner setup](docs/setup.md#github-actions-runner-selection). Local Apple Silicon checks remain separate from the hosted Intel matrix.

Dashboard tests cover API credentials/CSRF, escaped source, stale and late responses, and untracked opt-in. Chromium integration tests exercise the built dashboard against a disposable backend, including reload, session expiry, removal, keyboard access, and a mobile viewport. They use port 8899 by default; set `CODETRACE_E2E_PORT` if it is occupied. Browser installation is a development/test step, not an application requirement. The fixture has a 120-second health-readiness window and streams startup phases. Use `CI=true DEBUG=pw:webserver npm --prefix dashboard run test:e2e` to inspect startup checks.

The bulk history test waits up to 60 seconds for its 21 recorded review IDs to complete successfully before enabling retention; its total test bound is 120 seconds. Retention is reset before each scenario. Failed CI browser tests save Playwright traces and error context as the seven-day `dashboard-browser-failure` artifact. See [browser-test completion and diagnostics](docs/setup.md#background-review-completion-and-failure-diagnostics).

Real editor integration test on macOS:

```sh
cd extension
npm run test:host
```

After backend setup, the editor test downloads a test editor, matching CI, and owns a disposable backend, profile, and repository. It checks cookie/editor identity and fingerprint parity, scope contents, source diffs, new/deleted-range navigation, untracked inspection, stale rejection, reconnect, unchanged final source/index, and a backend that survives editor exit. The test runner supports current macOS app bundles whose executable is named `Code`.

For the complete Chromium → service restart → real editor workflow, first build the dashboard and install its Chromium dependency, then run `npm --prefix extension run test:vertical`. It checks matching persisted job/finding IDs and evidence in both interfaces, plus native comparison/filter commands, original-snapshot evidence guards, deleted-run refresh, indexed source and related-context results using an explicit synthetic model fixture.

To use an existing editor instead, set `CODETRACE_VSCODE_EXECUTABLE='/Applications/Visual Studio Code.app/Contents/MacOS/Code'` before `npm run test:host`.

## Delivery checkpoints

| Stage | Outcome | Progress |
| --- | --- | --- |
| 1 | Workspace and saved-change inspection | Implemented; its stdio transport is superseded by 3B. |
| 2 | Authenticated local backend, migrations, repository API, CLI start/health | 2A and 2B implemented and verified locally. |
| 3 | Dashboard changes workflow and extension migration to the shared API | 3A and 3B implemented; shared review integration completed in 4B. |
| 4 | Persistent review jobs, offline findings, shared history and feedback | 4A–4C complete: shared deterministic reviews, history, feedback, retention/deletion. |
| 5 | Optional validated local-model review | 5A–5B complete: validated provider, all-client controls and a documented real-model sample. |
| 6 | Incremental indexing and explainable related-context retrieval | 6A–6B complete: index jobs, search, checked source and optional AST/related review context. |
| 7 | Source evidence, opt-in provenance adapter, and run comparison | 7A/7B.1/7C.1–7C.2 implemented. 7B.2 live validation awaits configuration opt-in; evaluation proceeds independently in Stage 8. |
| 8 | Labelled evaluation jobs, dashboard comparisons, and hardening | 8A.1–8B implemented: corpus/scoring, persistent jobs, dashboard/model controls, human judgments, same-case comparisons and focused hardening. Stage 9 covers release readiness. |
| 9 | Accessible clients, fresh installation/upgrade, documentation, and demo | Planned. |

Each stage is split into small runnable checkpoints in the [delivery plan](docs/stages.md). Focused tests accompany implementation; the broader evaluation milestone follows the review/context work. The roadmap is estimated at 12–16 working weeks, with actual duration dependent on implementation and validation. No accuracy or performance claims are made before measurement.

Setup is explicit: `setup-backend.sh` prepares the locked API environment; `setup-dashboard.sh` builds the browser assets after backend setup; `setup-dev.sh` prepares the HTTP extension. README features, commands, and Mermaid diagrams are updated at each checkpoint to reflect implemented behaviour.

## Local package

```sh
npm --prefix extension run package
```

Use VS Code's **Extensions → Install from VSIX** to install `extension/codetrace-local-review-0.9.0.vsix`. It includes the MIT license and HTTP client, with no Python engine or token. Configure the separately started backend and register your trusted workspace first.

[Setup](docs/setup.md) · [Architecture](docs/architecture.md) · [API reference](docs/api.md) · [Database operations](docs/database.md) · [Historical stdio protocol](docs/protocol.md) · [Privacy](docs/privacy.md) · [Delivery stages](docs/stages.md) · [Status](docs/status.md)

Licensed under [MIT](LICENSE). Copyright © 2026 Hemant Soni.
