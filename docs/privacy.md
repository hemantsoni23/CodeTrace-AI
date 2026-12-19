# Local processing

## Current 1.0.0 boundary

The local MVP serves a dashboard and API, persists metadata/findings/evaluations in private SQLite, and optionally calls an explicitly configured loopback model. Source/diffs/prompts are transient, but model finding text can quote source. Later sections describe each feature; earlier stage-only descriptions are historical. No automatic agent capture is enabled.

Theme selection lives in page memory only; it creates no browser storage or new service record. Screenshots/exports are user-controlled copies and can contain paths or finding text. Release artifacts contain implementation, synthetic fixtures and license notices, never a token or user database. Uninstalling binaries does not delete state; use the [removal instructions](install-bundle.md) for the exact state directory, independent backups and optional separately opted-in lab configuration.

## Historical Stage 1 inspector

Stage 1 makes no network requests and has no account, telemetry, hosted backend, database, or model integration. It reads Git metadata and bounded source snapshots to display local diffs. Source and diffs exist in process/editor memory; CodeTrace does not persist them to disk.

Diagnostic output is limited to engine errors and lifecycle information. It does not deliberately dump source, diffs, or prompts. VS Code itself may retain editor/workspace state independently.

Default exclusions include `.env*`, key/certificate files, credential/secret-named components, virtual environments, build output, and common generated directories. Additional patterns can be configured. Git ignore rules apply to untracked candidates. Tracked files follow Git's tracked-file semantics even when matched by `.gitignore`; CodeTrace's privacy exclusions still apply. Filtering is not a guarantee that no sensitive content is present.

Paths are validated by both the engine and extension. Symbolic links, traversal, and `.git` contents are excluded. Repository code is not executed, and Git state is not modified by inspection. Workspace trust is required, but it is not a sandbox for Git or the configured interpreter.

Future model calls, persisted history, and recorded provenance will introduce separate data-handling requirements when those stages are implemented.

## Stage 2 service and registered repositories

The backend/CLI use loopback HTTP only. The backend reads Git metadata and bounded saved source only after an authenticated client explicitly registers a trusted canonical root. It uses private SQLite metadata and makes no external network/model calls. No telemetry or observability exporter is configured. Status reports database schema/count and an unconfigured model.

The private data directory stores an access token, process lock, discovery metadata containing the port/instance/PID, and `codetrace.sqlite3`. Registrations contain local canonical roots, Git metadata identity, display names, settings, and timestamps; the active selection is also retained. Root paths are returned only to authenticated clients. Directory/file permissions are checked before use. The token is not printed; diagnostics may show its file path. Credentials, cookies, CSRF secrets, submitted body/source/exception text are not deliberately included in logs or safe API errors. Access logging is disabled, credentials in query parameters are rejected, and responses are non-cacheable.

Changes/diffs are collected in memory and not retained. Root/Git identity is rechecked, symlinks and traversal are rejected, and skips/limits are disclosed. Worktree Git metadata may reside outside the source root; it is recorded separately, while source reads stay within the registered canonical root. Concurrent filesystem edits remain a limitation; these checks do not create an atomic filesystem snapshot or a sandbox.

Deleting a registration removes its configuration row, cascades its stored review jobs/findings, and clears a matching active selection. It never deletes repository files, Git state, or commits. Backups can retain older registration paths/settings until removed separately. Review metadata/findings now exist through 4A; index data does not. The [database document](database.md) defines private backups and recovery; source/diff/prompt content is not part of those database backups.

Browser session IDs and CSRF secrets are held in bounded process memory, with hashed session IDs as lookup keys. Cookies are HTTP-only and SameSite=Strict, scoped to `/api/v1`, and expire after an hour by default. The cookie has no Secure flag on loopback HTTP. Sessions disappear at restart; the access token remains in its private file. Browser origin/CSRF checks and local file permissions do not protect against malware running as the same user.

To remove service state, first stop that service and then remove only its configured data directory. For token rotation, stop all clients/service, remove its `access.token`, and explicitly restart; old credentials and browser sessions then fail. Do not delete state while the service is running. No repository files are involved in service-state deletion.

Future review/history/index/provenance workflows will add their own retention/deletion rules and optional loopback model calls. Their data handling will be documented when implemented. The no-network/no-storage description above applies specifically to the Stage 1 inspector, not the backend's local HTTP and registration/credential metadata.

## Stage 3A dashboard

The backend serves built browser assets locally, with no CDN, analytics, remote fonts, or browser-facing development server. The public shell contains no source, repository paths, or credentials. A restrictive same-origin content policy prevents inline scripts and remote connections; repository data still requires an authenticated API request.

The dashboard exchanges an entered token for the existing session cookie, clears the form on submission, and keeps CSRF only in memory. It uses neither localStorage nor sessionStorage for credentials, selection, or source. Reload restores CSRF through same-origin session inspection; expiry/restart returns to the connection form and unmounts the source view. Signing out revokes the session but does not stop the service.

Source is escaped text. Changing scope/repository, refreshing, or leaving the page discards the old diff from the view. Pending reads are cancelled when selections change. Browser developer tools, clipboard actions, screenshots, or browser internals can retain data independently; this is not a guarantee of forensic erasure. Database backups retain the registration semantics described above.

## Stage 3B HTTP extension

The extension now uses authenticated loopback HTTP instead of stdio. It reads a private user-owned token file, rejects symlinked or loosely permitted credentials, and sends bearer proof only to the explicitly configured `127.0.0.1` service. It does not place credentials in settings, URLs, webviews, or diagnostic response text. Environment proxies and redirects are not used.

The trusted workspace must match an existing canonical registration. The extension makes no registration, shared-selection, deletion, or shutdown mutation. Reconnect/closing the editor disposes local requests and source mappings while leaving the service running. Exclusions and collection limits are shared backend settings.

Source is fetched only for requested diffs and kept in read-only editor memory. Paths are revalidated locally, scopes remain separate, and stale fingerprints require refresh. Already opened VS Code documents or developer tooling can retain source independently; the extension does not promise forensic erasure. The Stage 1 no-network description is historical; current inspection uses loopback HTTP with no external service calls.

## Stage 4A deterministic review jobs

Source is collected transiently to capture and recheck the submitted scope fingerprint, parsed with Python AST, and never executed. The worker stores job requests/settings/paths/hashes, statuses/stages/timestamps, cancellation/retry relationships, safe errors, skips/limitations/counts, and static finding text with validated locations. PY001 findings describe the AST pattern and do not copy source excerpts. No raw source, diff, prompt, transcript, token value, or exception text is written to review storage or logs.

Idempotency keys are hashed at rest and remain associated with their jobs until deletion. A submitted job can continue after its client disconnects or signs out. Queued jobs resume after restart with their original fingerprint; interrupted running work requires explicit retry. Finish-time staleness is stored as a past check, not live freshness.

Removing a registration deletes its jobs/findings and clears selection, while leaving source/Git files intact. Independent backups can retain the previous review metadata and paths. Queue/job caps bound this checkpoint; more complete retention/history deletion controls follow later. No model or source-attribution adapter is enabled.

## Stage 4B review clients

Both interfaces submit explicit authenticated review/cancel/retry requests to the same backend. Submission keys stay in client memory for ambiguous retries; only their backend hashes persist. The dashboard keeps no source, findings, credentials, or job cache in browser storage. Its `#review=UUID` fragment contains a job ID only. The editor displays persisted metadata in native trees/read-only virtual documents and validates repository membership and local navigation paths.

Opening evidence fetches transient source with the original scope fingerprint and complete selected paths. Changed inputs produce a stale error while historical finding metadata remains available. Opened views are historical: freshness is checked on opening, not continuously. Browser/editor internals can retain document content independently of cleared client maps. Closing clients stops polling and leaves the separately running backend job intact. No model, source adapter, or external transmission is introduced.

## Stage 4C history and feedback

Schema 3 stores one explicit rating and update timestamp per finding, separately from the original review result; no free-text/source feedback is collected. Ratings are usefulness signals, not correctness or authorship claims. Clients keep ratings in memory and refresh from the same local API. History filters/pagination do not introduce a source cache.

Single-run and bulk finished-history deletion cascade jobs → findings → feedback, release hashed submission keys, and set surviving retry-child parent links to null. Registrations/source/Git files remain. Pending jobs must be cancelled and reach a terminal state before individual deletion; bulk deletion and pruning preserve pending jobs. Backups and opened browser/editor documents may retain historical data. Secure-delete SQLite configuration does not guarantee forensic erasure across filesystems, journals or independent copies.

Global age/count retention is opt-in and disabled on upgrade. Enabling a limit authorises automatic deletion of terminal history at startup and about every minute between jobs. Manual pruning uses the saved policy. A stopped service performs no maintenance; long work can delay it. The 1,000-total-job cap remains and can reject submissions until finished history is removed. Disabling retention cannot restore deleted records. See the [4C walkthrough](stage-4c.md) and [API contract](api.md).

## Stage 5 local-model review

Deterministic mode remains offline. Explicit local-model reviews send only bounded saved-snapshot excerpts to the configured exact loopback runtime, with no CodeTrace credential, environment proxy, redirect following, tools, model download or silent fallback. Readiness sends no repository source. The caller confirms the separate runtime has cloud features disabled; reported local model metadata and loopback addressing are not process attestation and cannot prevent that runtime's independent network activity.

Source/comments/model text are untrusted. Schema and supplied-line checks constrain evidence locations but do not prove correctness or prompt-injection resistance. No raw prompt, raw model response, thinking text or dedicated source/diff snapshot is retained. Validated model titles/descriptions/suggestions may quote source despite the prompt, including potentially complete short snippets; that text is retained with history and can be removed using existing deletion/retention. Independent backups/open documents remain separate.

Jobs retain explicit provider/model/runtime URL and bounds; results record reported version/digest, context scope/bytes, attempts/latency and final-valid-response token counters when supplied. A digest is runtime-reported at readiness, not a weights-pinning guarantee. Invalid-output retries can consume extra unreported tokens. Cancel/shutdown closes CodeTrace's waiting connection without guaranteeing the runtime stops computing. Error bodies are discarded in favour of safe job codes; no partial findings are committed. Test fixture output is labelled fixture, and stub/fixture tests are not real-model quality evidence.

Both clients require explicit local-only confirmation and exact installed-model selection. Dashboard form settings are transient until a job is submitted; provider options then persist with that job. Ollama and its model storage are managed separately from the project and CodeTrace history. The earlier project-local test installation was removed; `.local-runtime/` remains ignored to prevent accidental inclusion of future local artifacts. The [5B walkthrough](stage-5b.md) explains runtime startup/shutdown and the [sample report](model-verification.md) documents authorised synthetic inputs.

## Stage 6A index metadata

Explicit indexing reads saved tracked Python files plus only selected untracked paths through the registered root. Exclusions and file/byte/metadata/time bounds apply. No model or repository code runs. The index retains relative paths, content hashes, extractor version, symbol/import/call names, lexical containers/ranges, parse/skip limitations and index job options/progress/errors. It does not retain full source, comments, literals, defaults, docstrings or full ASTs. Identifier/module/path metadata can still be sensitive.

Index clear deletes that repository's index generation, file/symbol metadata and finished index jobs/keys. Pending index jobs block clearing until cancelled/finished. Review history/ratings and registered source/Git files are separate. Review-history retention does not prune index jobs. Removing a registration cascades its index and review metadata; backups remain independent. Index metadata is historical with no live freshness promise, and syntactic candidates are not verified relationships or authorship evidence. See [6A](stage-6a.md).


## Stage 6B search and context

The index also retains bounded casefolded Python identifier names/frequencies, extracted from syntax rather than comments, literal values or docstrings. These identifiers, paths and structural names can be sensitive. Search queries and raw matching source are not persisted by CodeTrace. Search results are historical metadata; a checked source request rereads only a registered, currently allowed file and verifies generation/hash before returning a bounded excerpt. Explicit source opening may read an explicitly indexed untracked file; automatic related-context selection only permits currently tracked files.

Context preview collects the chosen saved snapshot and returns ephemeral excerpts without contacting a model or creating a job. Diff + AST uses that snapshot's after-side content; related candidates use checked saved worktree content, which can differ from staged content. Scope labels, hashes, selection reasons, omissions and limits disclose that distinction. Missing/stale candidates are omitted visibly. Context and source reads use the existing root/path/no-follow safeguards and bounded inputs; freshness means matched when read, not continuously current.

Expanded model reviews explicitly send these bounded excerpts to the selected loopback runtime. Context mode defaults to diff-only. Related code is candidate context and never authorizes findings outside supplied changed after-side lines. Results retain context references/options and a separate related-source completion check, without raw source/prompt/context payloads. Model findings can quote source; existing history deletion/retention and independent backup disclosures still apply. Dashboard source stays escaped in memory, with no browser storage. Read-only editor documents may retain text independently. No vectors, external search, watcher, agent hooks or global runtime configuration are introduced.


## Stage 7A source labels and fixture evidence

An authenticated explicit label stores a self-report of human or AI assistance for an exact saved scope fingerprint, file hash/path and optional changed after-side range, plus selected untracked paths, generated ID and timestamp. There is no free-text note or inferred agent/model field. These labels are independent of finding usefulness, immutable original review findings and the model performing review. Missing evidence means unknown, and conflicting/partial/mixed user reports remain disclosed. No authorship percentage is calculated.

The provenance report transiently recollects a registered saved snapshot using existing reader bounds/root safeguards, resolves labels against changed after-side lines and returns metadata only. A requested old fingerprint is refused after edits. Matching at capture is a past observation. Content restored to an identical fingerprint can reveal its old labels again; labels do not establish a continuous edit history. Both clients render evidence as escaped text and keep no provenance source cache in browser storage. Open editor documents can retain historical metadata independently.

The neutral event schema contains bounded adapter/version, optional independently reported agent/model, timezone-aware timestamp, repository-relative path, operation, hashed session and pre/post fingerprints/ranges. The fixture mapper uses transient bounded pre/post text, stores only metadata and marks missing/stale/unsupported/ambiguous mapping explicitly. Fixtures never establish recorded AI attribution. There is no public ingestion route, active real adapter, agent hook, transcript scanning or Git-note writing in 7A.

Labels and fixture events are capped at 500 each per repository. Explicit label removal and registration cascade remove active metadata; review retention and index clearing do not. Independent backups and open views can retain older metadata, with no forensic-erasure guarantee. See the [API](api.md) and [database guide](database.md).


## Stage 7B.1 adapter assessment and examples

The capability endpoint returns a dated built-in assessment, not detected installed-agent/runtime state. The service never launches Codex or reads agent configuration/transcripts for this request. The supplied-example inspector requires an authenticated registered canonical root and browser write proof. It accepts a narrow hook-input subset, scans bounded patch headers as unverified hints and does not open candidate files, execute tool commands or contact a model/agent.

Only supplied model metadata, hint paths/actions, presence of a tool response and SHA-256 session/invocation identifiers are returned. A hash is a correlation identifier, not encryption or authorship proof. Missing model names stay unknown. Raw commands/output, transcript paths and raw session/turn/tool identifiers are not returned or persisted. Unknown extra event fields are ignored rather than interpreted; this is not full upstream schema or tool-success validation. Error responses do not echo raw input.

The dashboard keeps examples only in memory and clears input after successful inspection; input/repository changes and request cancellation discard obsolete responses. Browser/editor internals can retain text independently. No event, label, job or capture setting is created. Existing fixture-only event-storage guards and unknown attribution remain. Live capture needs a separate explicit configuration review and verification; 7B.1 installs nothing to disable or uninstall.

## Stage 7B.2 validation lab preparation

The standalone lab is separate from the backend and limited to a synthetic sample.py under a new private temporary directory outside existing Git workspaces. `prepare` creates an inactive configuration proposal, not an installed hook. A collector invocation accepts bounded supplied pre/post metadata and reads only that watched file. It retains hashes, phase/tool/time, optional supplied model, correlation hashes and fixed diagnostic counts. Source bytes and raw hook JSON, commands, outputs, transcript paths and original identifiers are discarded. No transcript/config discovery, network call, service token, Git mutation or agent launch occurs in the lab CLI.

A later real-session experiment requires explicit configuration approval and normal Codex hook trust. Codex itself can retain prompts/tool text/session history according to its own settings; the collector does not control that storage or make a local-only claim about Codex model calls. Hook input can be supplied by another local process, hashes are not encryption/attestation, and boundary observations cannot prove exclusive authorship or continuous edit history. Reports always keep attribution unknown and capture unverified/unsupported. Lab state is separate from backend retention/backups; see the [recording method and cleanup](stage-7b-2.md).

## Stage 7C.1 historical comparison

Comparison is an authenticated read of two retained completed runs from one repository registration. It reads no current source/Git/labels and sends no model or agent request. It returns original retained findings and configuration, plus transient candidate groups/counts/differences. Retained model prose can quote source, so a saved comparison report has the same disclosure as saved job JSON. It contains no service token, raw prompt or newly collected source. Browser/CLI exports are independent copies and do not disappear when backend history is deleted.

Comparison keys are hashes of a documented exact finding tuple, not encrypted identities, provenance evidence or proof of semantic equivalence. User feedback and source labels do not affect matching or turn unknown authorship into a recorded claim. Counts are not accuracy, quality or authorship percentages. Comparisons are not persisted by the service; existing job deletion/retention governs later availability. Live Codex capture is still disabled. See the [7C.1 guide](stage-7c-1.md).


## Stage 7C.2 client comparison state

Baseline/candidate selections, comparisons and finding filters stay in connected client memory, with no browser storage or backend comparison record. Filtering is a display operation and does not write feedback, labels, jobs or model requests. Original retained model prose may quote source and is rendered as inert text. Requests can be cancelled or superseded without cancelling a saved review.

History refresh and local history changes invalidate the active comparison; changes in another client require an explicit comparison/refresh/evidence read. Evidence opening rechecks retained history, the original scope/fingerprint and every selected untracked path. Changed source is refused rather than reconstructed from metadata. Already opened VS Code documents and exported/copied reports can survive backend deletion independently. These checks describe the read instant and do not continuously monitor files. See the [client guide](stage-7c-2.md).


## Stage 8A.1 synthetic evaluation

The installed backend includes public MIT-licensed synthetic before/after fixture source and implementation-authored draft labels. The offline evaluator reads only this named corpus, materializes a fresh private temporary Git repository per case and deletes it after evaluation. It does not inspect/register existing repositories, discover service state, read a token, call a model or enable an agent hook. Fixture code is parsed and never executed. Hard termination or a machine crash can leave temporary directories; this is not forensic erasure.

Reports include dataset version/hash/label limitations, run UUID/times, Python/Git/backend/engine/system/architecture, configuration, findings and per-case scores/coverage/errors. They exclude raw fixture source/diffs, prompts, absolute temporary roots, hostnames and credentials. Existing static PY001 finding prose does not quote source. `--output` explicitly creates a private 0600 JSON file and refuses existing files/final symlinks. Stdout can be copied or redirected independently under the user's shell permissions.

Evaluation reports are not stored by the service, so service history retention, registration deletion and backups do not manage them. Delete an owned export explicitly when no longer needed. Provenance is unevaluated; draft-label precision/recall are exact-rule/anchor proxies, not verified authorship or independently judged usefulness. The designated held-out split is public and implementation-authored, not a confidential independent benchmark. See the [protocol](evaluation.md).


## Stage 8A.2 saved evaluations

Authenticated evaluation submission stores a pinned, source-free manifest of the public synthetic corpus and its draft labels, then persists job configuration/progress/lifecycle and a final report. No arbitrary repository/file path, custom corpus, transcript or model configuration is accepted. Evaluation uses disposable synthetic workspaces, with no registered repository or model required. Before/after source remains public package data and is not copied into the service database.

Reports contain findings, dataset/configuration versions, counts, timing and Python/Git/backend/engine/OS/architecture, with no raw source/diff/prompt, private temporary root, hostname or token. Partial reports disclose unfinished cases and preserve known-issue denominators. This does not make draft labels independently verified or add source attribution. The shared worker removes temporary repositories after handled execution; hard termination can leave temporary state.

Saved evaluations are independent of repository deletion, review retention and index clearing. Explicit terminal evaluation deletion removes its row/key/report and an unreferenced manifest from active state. Service backups and exported JSON are independent copies. Source-free HTTP inspection is authenticated, writes use existing cookie Origin/CSRF guards, and JSON responses are bounded. No agent hook or global runtime setting changes. See the [database guide](database.md), [API](api.md) and [8A.2 walkthrough](stage-8a-2.md).

## Model evaluation and judgments (8A.3)

The dashboard evaluation workspace runs packaged synthetic cases, independently of registered workspaces. Explicit installed-model settings send bounded synthetic source to the confirmed loopback runtime. No runtime/model is installed, downloaded, started or reconfigured. Production provider readiness/output/timeout protections still apply; caller confirmation of cloud-disabled configuration is not process/network attestation. Related evaluation builds a temporary private index using only that case's tracked synthetic files; it cannot retrieve a registered repository's source/index.

Stored evaluation options include the selected local runtime origin, exact tag, context/budget/deadlines and optional case IDs. Per-case reports retain observed model/digest/runtime, context hashes/ranges/reasons/effective mode and available counters. They omit source/diffs/prompts/raw model answers/private workspace roots/tokens; validated model finding text can quote source. Source inspection is an explicit authenticated read from the hash-matching installed synthetic bundle and is rendered as text, not persisted as evaluation evidence. Browser memory is cleared on leaving/reloading detail; it is not put in browser storage.

Human decisions contain original finding IDs, verdicts, expected issue IDs, per-case revisions and update times, without free-text or an authenticated reviewer identity. They are self-entered judgments against draft labels, not independently verified ground truth or authorship evidence. Clear retains a small null-decision revision tombstone; full evaluation deletion removes judgments/tombstones and unreferenced stored manifest metadata. Immutable original reports are unchanged by judgments. Independent backups and exports can retain past decisions. Browser JSON downloads use browser/OS permissions; explicit CLI exports create new private 0600 files. All full detail responses including judgments remain bounded to 4 MiB.

## Saved evaluation comparisons (8B)

Comparisons are authenticated reads of retained reports/current judgment revisions. They read no installed corpus source, current repository/Git, model/runtime or agent. Responses contain compact dataset/case metadata, original evaluation options, observed model/digest/runtime/context counts, environment, aggregate/per-case metrics and current revisions; finding prose, raw source, prompts, raw model output, private workspace roots and credentials are omitted. Label titles/runtime metadata remain untrusted text and are escaped in the dashboard.

Baseline/candidate pins and transient comparisons stay in memory; cancelled/obsolete reads cannot restore old results. Refresh/local history or judgment mutations clear the displayed observation. Other clients' edits/deletion require another explicit read. CLI/browser exports contain that historical observation and can remain after evaluation deletion; browser download permissions follow the browser/OS, while CLI exports create new private 0600 files. No comparison row, telemetry, ranking or shared-worker task is persisted. Human judgments and draft synthetic labels remain distinct from independent ground truth or authorship evidence.
