# Delivery stages

Each checkpoint must be runnable and independently reviewable. Its handoff records the outcome, changed files, verification, manual test steps, remaining gaps, and a suggested commit message. The project owner commits and pushes manually. End an iteration at its checkpoint rather than implementing several stages at once.

The roadmap now targets a shared local Python backend, browser dashboard, editor extension, and CLI. The spec's 12–16 week estimate is planning guidance, not a deadline. Stage 1 remains the completed extension/inspection foundation; it is not the new platform's first end-to-end milestone. That milestone finishes at **4B** below.

## Roadmap

| Stage | Deliverable | Checkpoints | Status |
| --- | --- | --- | --- |
| 1. Workspace and changes | Trusted local workspace, Python stdio engine, scope-separated saved snapshots, diffs, and range navigation. | Existing [walkthrough](stage-1.md) and [verification](status.md). | Implementation complete and verified locally. |
| 2. Shared backend | Explicit service lifecycle, versioned API, local authentication, migrations, repository registration, and CLI startup/health. | **2A:** service/configuration/authentication contract; **2B:** repository registry and change API. | 2A and 2B complete. |
| 3. Dashboard and shared clients | Dashboard repository/change pages and an extension that connects to the same backend. | **3A:** dashboard shell and repository/change workflow; **3B:** migrate the extension from stdio to HTTP. | 3A and 3B complete. |
| 4. Offline review jobs | Persistent background review jobs, deterministic findings, evidence navigation, shared history, and feedback. | **4A:** worker/lifecycle and one AST rule; **4B:** dashboard and extension review flow; **4C:** history, feedback, retention, and deletion. | 4A, 4B and 4C complete; Stage 4 complete. |
| 5. Optional local AI | Explicit installed-model selection, bounded context, validated output, transparent failure, and measured real-model behaviour. | **5A:** provider integration/contract; **5B:** both-client controls and real-model verification. | 5A and 5B complete; Stage 5 complete. |
| 6. Code intelligence | Incremental file/symbol indexing and explainable lexical/structural retrieval beyond the diff. | **6A:** AST extraction/index jobs; **6B:** bounded retrieval, search, and context inspection. | 6A and 6B complete locally. |
| 7. Provenance and comparison | User labels, recorded evidence, conservative mappings, one supported opt-in adapter, and disclosed run comparison. | **7A:** labels/event contract and fixture mappings; **7B:** agent capability spike/adapter; **7C:** review filters and comparison. | 7A/7B.1/7C.1–7C.2 implemented; automatic capture remains unsupported pending separate 7B.2 configuration/validation. |
| 8. Evaluation and hardening | Labelled evaluation jobs, dashboard comparisons, regression coverage, and measured recovery/security behaviour. | **8A:** datasets/CLI/jobs/metrics; **8B:** comparisons and local security/recovery tests. | 8A.1–8B complete locally: corpus, scoring, durable jobs, dashboard/model controls, judgments and same-case comparisons. |
| 9. Portfolio release | Accessible clients, complete local CLI/setup, upgrade checks, packaging, notices, architecture/API docs, and demo. | **9A:** usability/install/upgrade; **9B:** reproducible demo and release handoff. | Complete locally; see [release record](release.md). |

The old six-stage roadmap is superseded. Offline review moves behind the shared-service/client foundation; broad evaluation follows indexing and provenance so it can compare the planned modes. Focused unit, API, and integration checks accompany each checkpoint. Stage 8 adds broader evaluation and hardening rather than postponing all testing until then.

## Checkpoint acceptance criteria

### 2A — service and API foundation

- Record backend/frontend library choices after checking their maintained official documentation. Define API schemas, safe error codes/request IDs, version compatibility, configuration, and data-directory locations before adding routes.
- Provide explicit CLI service start/stop and health commands. Bind to `127.0.0.1` on a configurable port; report conflicts and unavailable services. Do not silently start or install dependencies from a client.
- Generate a high-entropy local token in a file with restrictive permissions; no token in URLs, logs, or browser storage. Define token-file configuration for the extension and authenticated non-browser requests.
- Define and exercise dashboard token-to-session exchange using HTTP-only, same-site cookies, expected-origin checks, and CSRF protection for state-changing requests. Reject unexpected origins and wildcard CORS.
- Keep unauthenticated health limited to minimal readiness; detailed database/model diagnostics require authentication. Add API tests for authentication, origin/CSRF rejection, and safe errors.

**Exit:** CLI health identifies one explicitly started local service; the authentication/session contract is exercised without reading a repository. Suggested message: `feat: add authenticated local service foundation`.

**Completed locally:** implementation, locked setup, 33 backend tests, CLI loopback lifecycle tests, and formatting/lint. See the [2A walkthrough](stage-2a.md), [API contract](api.md), and [verification status](status.md). No repository registration or dashboard is claimed by this checkpoint.

### 2B — repositories and persistence

- Add versioned SQLite migrations, transactions/foreign keys, and a repository registry with explicit canonical-root allowlisting. Define backup, migration failure, and rollback behaviour.
- Support register/list/switch/remove through the API; removal must never delete repository files. Disclose whether dependent local metadata is retained or deleted.
- Reuse the existing Git/path/snapshot logic in the backend, with validated repository IDs and relative paths. Expose branch, staged/unstaged changes, diff fingerprint, untracked opt-in, skips, exclusions, and configurable bounds.
- Test registration boundaries, symlinks/traversal, unusual paths, restart persistence, request limits, and deletion semantics. Avoid new per-client storage/business logic.

**Exit:** CLI/API manage multiple allowed repositories and return the existing bounded snapshots from the shared service.

**Completed locally:** private schema-1 migrations, canonical-root registry and identity checks, active selection, shared Git package, metadata/diff routes with fingerprint preconditions, CLI registration/inspection/removal/backup, and API reference with request/response examples. See [walkthrough](stage-2b.md) and [database operations](database.md). The dashboard and editor HTTP integration are still planned.

### 3A — dashboard repository/change workflow

- Add a TypeScript dashboard served from the backend's origin, with the session flow from 2A. Development-origin exceptions must be explicit and narrow.
- Show service status, repository list/register/remove/switch, branch, changes, old/new hunks, skips, and snapshot scope. Render source as escaped text.
- Include loading, empty, failure, stale-data, keyboard, and responsive states. Use typed API contracts rather than reproducing Git logic in the browser.

**Exit:** a user starts the service, authenticates, registers a trusted repository, and inspects its saved changes in the dashboard.

**Completed locally:** same-origin React/TypeScript/Vite dashboard, generated API types, session restoration/expiry, repository management, scoped old/new hunks, stale handling, escaped source, responsive layout, and unit/backend/browser checks. See the [3A walkthrough](stage-3a.md) and [verification status](status.md). The editor migration is now complete in 3B.

### 3B — extension migration

- Connect through loopback HTTP using the configured local token file, with authentication/version/timeout/restart diagnostics and workspace trust checks.
- Match the trusted editor root to an explicitly registered canonical repository; do not register arbitrary paths silently. Validate every navigation target locally.
- Preserve the Stage 1 diff/range behaviour while reading backend snapshots. Dashboard and extension must see the same repository identity and fingerprint for unchanged inputs.
- After HTTP parity tests pass, remove the stdio client/launcher path from the extension. Closing the editor must not stop the separately started backend.

**Exit:** both clients use one backend and see the same repository and change data. The stdio prototype is superseded, not maintained as a second stateful review engine.

**Completed locally:** HTTP-only extension with private token-file/loopback validation, canonical registration matching, shared generated API types, on-selection diff requests and fingerprints, local path/range checks, safe restart/auth diagnostics, and independent backend lifecycle. Actual backend/cookie-client parity, editor-host and installed-package checks are documented in the [3B walkthrough](stage-3b.md) and [verification status](status.md). The legacy stdio client/launcher/dispatcher/CLI and protocol-only tests are retired; the backend keeps the shared Git library.

### 4A–4C — offline vertical slice and history

**4A completed locally:** schema-2 jobs/findings, durable queue and one worker, idempotency, cooperative cancellation/retry/restart recovery, conservative PY001 AST check, validated/deduplicated source-free findings, CLI/API operations, and migration/lifecycle tests. See [4A walkthrough](stage-4a.md), [API reference](api.md), and [verification](status.md). Dashboard/editor review controls are now implemented in 4B; full history/retention controls remain 4C.

**4B completed locally:** both-client submission/progress/cancel/retry, latest 20 persisted runs and open-by-ID, static finding details, unknown attribution, and fingerprint-checked evidence. Chromium → restart → actual VS Code host verifies identical persisted job/finding IDs. See the [4B walkthrough](stage-4b.md). Stop for owner testing/push before 4C.

**4C completed locally:** filtered/paginated history, explicit usefulness ratings, retained-data disclosure, confirmed per-run/global/repository finished-history deletion, and opt-in age/count retention. Schema-3 migration preserves jobs/results and backs up prior databases. Both clients and CLI share the same API. See the [4C walkthrough](stage-4c.md). Next checkpoint: 5A, after owner testing/push.

- **4A:** persist queued jobs before dispatch, with one bounded worker active across repositories by default. Keep job status separate from execution stage. Support idempotency keys, cooperative cancellation, explicit retries, and restart recovery to `interrupted` for formerly running jobs; define queued-job recovery as well.
- Capture the review scope/fingerprint, run one narrow AST rule, validate/deduplicate findings against the analysed snapshot, and persist safe errors, limitations, timestamps, and results. Disclose parse failures, skipped files, stale inputs, and cases where no checks ran.
- **4B:** provide start/progress polling/cancel, recent persisted runs, and finding/evidence views in the dashboard and extension. Opening the same run must show the same IDs and results, including after a service restart. Keep unsupported source attribution unknown. Test stale snapshots, overlapping scopes, cancellation, and client/service restart.
- **4C:** add filtered/paginated history, useful/not-useful/unresolved feedback, retained-data disclosure, configurable retention, and per-run/all-history deletion with tested cascades. Store no raw source, diff, or prompt by default; disclose source quoted in findings.

**First end-to-end milestone, at 4B:** dashboard repository registration → scoped snapshot → persisted background job → deterministic finding/history → the same finding opened by the extension. A restart preserves completed runs and exposes interrupted work honestly. No model is required.

### 5A–5B — optional local model

**5A completed locally:** typed deterministic/local-model/fixture contract, explicit Ollama-compatible readiness and installed-model configuration, bounded context and async transport/deadline/cancellation, independent schema/location validation, at most one invalid-output retry, persisted provider metadata/errors, and CLI/API controls. Additive schema 4 preserves history. Both clients can read model runs; selection controls and real-model verification remain 5B. Tests use clearly labelled fixtures/stubs; no installed model/runtime or quality result is claimed. See the [5A walkthrough](stage-5a.md). Stop for owner testing/push before 5B.

**5B completed locally:** explicit dashboard/native installed-model selection and readiness controls, separate offline default, bounded form settings and late-response invalidation. Qwen2.5-Coder 7B ran on M4/24 GB using authorised synthetic cases; the [report](model-verification.md) records latency, intended detections, a false positive and category weaknesses. See the [5B walkthrough](stage-5b.md). Stage 5 is complete; stop for owner testing/push before 6A.

- Add deterministic/local-model/fixture provider interfaces; fixture responses must never be presented as real model output.
- Require explicit installed-model selection and loopback-only runtime configuration. Check readiness, bound context/timeouts, and treat comments/code/model output as untrusted data.
- Validate structured output independently, permit at most one bounded invalid-output retry, reject invented locations, and disclose provider/model/scope/latency/limitations. Show token counts only when supplied by the runtime.
- Show unavailable-model/invalid-output/timeout/cancellation states in both clients; never silently change provider. Exercise a real installed model and manually judge an initial sample without making deterministic CI depend on it.

**Exit:** either client can request a real local-model review, with transparent failures and a fully usable deterministic alternative.

### 6A–6B — indexing and retrieval

**6A completed locally:** bounded incremental saved-Python extraction, content/parser-version reuse, explicit untracked opt-in, durable index jobs in the shared FIFO worker, additive schema-5 file/symbol/generation tables, status/file APIs and CLI, dashboard progress/metadata/clear controls. Invalid syntax, omissions and truncation are visible; failure/cancellation preserve the prior generation. See the [6A walkthrough](stage-6a.md). The [6B walkthrough](stage-6b.md) completes Stage 6 with ranked filename/symbol/identifier search, generation/hash-checked source, offline preview and optional diff/AST/related model context in the shared worker. Related candidates are tracked-only and cannot authorize finding locations. Schema 6 preserves legacy jobs/keys and adds bounded identifier metadata. Stop for owner testing/push before 7A evidence labels and provenance contracts.

- Extract enclosing functions/classes, imports, symbols, and conservatively labelled candidate references. Invalid syntax retains diff-only behaviour with a visible limitation.
- Persist an incremental content-hash index of paths/symbols/ranges, not full source by default. Handle changes, deletes, renames, exclusions, interrupted indexing, and recovery.
- Add filename/symbol/lexical search and bounded related-context selection. Record why each context item was selected and what was truncated; show index progress and context limitations in the dashboard.
- Retain diff-only and diff-plus-AST modes for comparison. A whole-repository index is not required for the first review; vector search remains conditional stretch work.

**Exit:** reviews can use explainable related code beyond the diff, and fixed fixtures verify incremental updates and selected context.

### 7A–7C — evidence and comparison

**7B is split into reviewable checkpoints. 7B.1 completed locally:** current official Codex documentation and installed CLI/version-specific schema inspection, a dated API/CLI/native assessment, and bounded dashboard/CLI inspection of synthetic hook examples. Raw input is discarded, capture remains disabled/unsupported, and no recorded attribution is created. See the [investigation](codex-capability-investigation.md) and [7B.1 walkthrough](stage-7b-1.md). **7B.2 preparation implemented:** a standalone disposable one-file lab, inactive concrete hook proposal, bounded metadata/hash collector, ambiguity diagnostics and scoped cleanup instructions. See the [7B.2 guide](stage-7b-2.md). **Live validation is pending owner approval of the actual configuration**, ordinary Codex hook trust and observed pre/post tests. No real adapter is enabled. If sufficient evidence remains unavailable, retain the fixture-backed fallback.

**7A completed locally:** exact-snapshot file-change/range self-reports, conservative partial/conflict/mixed-label resolution, metadata-only history/deletion, both-client evidence views and CLI/API. Additive schema 7 preserves review/index data. The neutral event contract and exact pre/post operation mapper are fixture-tested, including missing identities, overlap, moves, undo and edits. Fixtures cannot become recorded AI; no real adapter/agent hook is enabled. See the [7A walkthrough](stage-7a.md). Stop for owner testing/push before the 7B capability investigation.

- Default to unknown; distinguish user-labelled human/AI from recorded/mixed/ambiguous evidence. Bind labels to fingerprints/ranges and keep observed agent/model fields independent.
- Test the neutral event schema and conservative snapshot/hunk mappings with synthetic events, including missing data, overlaps, moves, undo, and subsequent edits. Source labels appear in both clients with evidence drill-down.
- Investigate one agent's current documented events with an explicit opt-in configuration. Capture minimal metadata, preserve unrelated hooks, and document disable/uninstall and unsupported edit paths. If sufficient evidence is unavailable, ship the fixture-backed contract and document that no real adapter is supported.
- Add history filters and candidate added/resolved/persisting finding comparison with disclosed matching rules and snapshot differences. No authoritative authorship percentages or semantic-equivalence claims.

**7C is split into runnable checkpoints. 7C.1 implemented:** authenticated historical comparison API and CLI, versioned exact candidate keys, ambiguous duplicates, saved input/reviewer/context differences and immutable original results. Two completed same-registration runs are read in one transaction; no source/model call or comparison persistence. See the [7C.1 guide](stage-7c-1.md). **7C.2 implemented:** explicit baseline/candidate controls, stable pins across history paging/filtering, view-only finding/group filters, full original counts/configuration/limits, cancellation/obsolete-response guards and original-run evidence rechecks in dashboard/native clients. See the [7C.2 guide](stage-7c-2.md). 7B.2 activation remains pending explicit opt-in independently; no hook is enabled by comparison work. Stop for owner testing/push before 8A evaluation work.

**Exit:** supported evidence is traceable, unavailable evidence stays unknown, and review comparisons disclose their matching limits.

### 8A–8B — evaluation and hardening

**8A is split into independently runnable checkpoints. 8A.1 implemented:** a versioned 24-case synthetic corpus (16 development/8 designated held-out), explicit draft labels/rationales/anchors, exact rule/anchor scoring, production reader/PY001 evaluation and offline dataset/run CLI with private JSON export. Full denominators retain unsupported/skipped/unfinished known issues; duplicate/partial/ambiguous/undefined-rate behavior is documented and tested. No service, model or active hook is required. See the [8A.1 guide](stage-8a-1.md) and [evaluation protocol](evaluation.md).

**8A.2 implemented:** persistent evaluation dataset/run/job metadata, shared authenticated API and CLI lifecycle, idempotency/cancellation/recovery/deletion and migration preservation using the shared runner/scorer. Dataset manifests and reports persist in schema 8, sharing one FIFO with reviews/indexes. See the [8A.2 walkthrough](stage-8a-2.md). **8A.3 implemented:** global dashboard controls/history/results, explicit local-model/context runs, bounded case subsets, hash-pinned source inspection and revision-checked human issue assignments. Model quality remains null until every eligible case is decided; draft-label and subset limits stay visible. See the [8A.3 walkthrough](stage-8a-3.md). **8B implemented:** same-case evaluation comparisons across dashboard/API/CLI, explicit scoring-method/quality eligibility, coherent report/judgment reads, cancellation/refresh/export and focused auth/corruption/concurrency/size checks. See the [8B walkthrough](stage-8b.md). Draft synthetic scores do not establish independent accuracy; provenance coverage remains unevaluated in 8A.1. Stage 9 release readiness is completed below; owner publishing remains separate.

- Label 20–30 authorised/synthetic changes, separating development and held-out examples and documenting labelling/ambiguity rules. Define duplicate/partial issue matching before scoring.
- Add persistent evaluation datasets/jobs/runs, reproducible CLI commands, dashboard results, and comparisons across deterministic, diff-only model, AST-context, and retrieval modes where available. Document when the CLI calls shared services directly versus the running API.
- Report dataset size, precision/recall, false positives per clean change, location validity, latency, failures, and provenance coverage/unknown/ambiguity rates. Keep model configurations and hardware visible; do not invent performance or accuracy claims.
- Expand security and resilience checks: auth/origins/CSRF, repository boundaries, migration/corrupt data, idempotency, concurrency, cancellation, restart, pagination, shared-client contracts, incremental indexing, and escaped malicious source/model text.
- Exercise end-to-end dashboard → job → finding → extension → restart/history workflows. Keep deterministic tests independent of paid or installed model services. Record the history-based Git fixture scope rather than claiming mocked metadata covers it. Stage 9 adds two disposable clones of an existing commit for staged/unstaged and rename/deletion coverage; it does not create commits.

**Exit:** evaluations are repeatable from CLI and dashboard, with measured limitations and meaningful local security/recovery coverage.

### 9A–9B — release readiness

- Finish dashboard/extension keyboard, accessibility, light/dark, responsive, loading/empty/error/stale states and navigation checks.
- Provide complete CLI setup/start/stop/health/evaluation workflows and clear interpreter/runtime/model prerequisites. Prefer one backend serving the built dashboard; no mandatory cloud, container, account, vector database, or external queue.
- Test fresh install and upgrade/migration on the target desktop, package the extension, verify MIT/dependency/model notices, and document local data deletion and adapter removal.
- Update README, Mermaid architecture/workflow diagrams, API/privacy/setup/evaluation docs, screenshots, a synthetic demo, and an evidence-based portfolio description. Publishing remains the owner's choice.

**Exit:** another developer can start, inspect, review, evaluate, and understand the platform locally from the documentation.

**9A and 9B completed locally:** 1.0.0 theme/keyboard/responsive/error polish, selected automated accessibility checks, packaged native-host theme checks, isolated fresh-wheel install and preserved 0.17.0/schema-9 upgrade, explicit build/verification scripts, MIT/dependency/model notices, checksums, current README/API/setup/Mermaid/privacy docs, synthetic screenshots/demo, onboarding and portfolio guidance. See the [release record](release.md) for observed checks and platform/benchmark limits. No publication, new commit, active agent capture or global runtime change is part of this release. Optional 7B.2 live capture validation stays unsupported/separate.

## Documentation and scope rules

At every checkpoint, update README feature/status claims, runnable commands, and Mermaid diagrams when the architecture or workflow changes. Keep current behaviour separate from planned components. Update `docs/status.md` with checks actually run; configured CI is not a successful hosted CI run.

HTTP is local transport, so deterministic reviews can use loopback API requests without external network access. Repository code/tests are never executed by review. Unsaved buffers, extra languages/adapters, hosted providers, collaboration/accounts, pull-request actions, and automatic fixes remain stretch work unless separately selected.
