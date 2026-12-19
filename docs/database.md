# Local database operations

The backend initialises `codetrace.sqlite3` in its configured private data directory before publishing service readiness. Schema version 1 introduced registrations and shared selection. Schema **2** added persistent review jobs and findings; schema **3** added explicit feedback/retention schema **4** added provider configuration and waiting-state metadata; schema **5** adds index jobs and file/symbol/generation metadata; schema **6** adds identifier frequencies and optional review-context configuration; schema **7** adds source labels and provenance evidence metadata; schema **8** adds pinned evaluation manifests/jobs/reports; current schema **9** adds separate revision-checked human case judgments. Full source, diffs, prompts, raw exception text, and token values are not stored.

## Schema and migration contract

- The database uses a CodeTrace application ID, `PRAGMA user_version`, and a `schema_migrations` ledger. Startup rejects an unrecognised application/schema or a newer schema; it does not replace or downgrade it.
- Initial schema creation and every pending migration run inside one explicit transaction. A failed migration rolls back statements and version changes. Previously stored registrations remain intact.
- Before upgrading an existing nonzero schema, the service creates a consistent private SQLite backup. Initial empty-state creation does not need a backup. Migration SQL is versioned in `backend/src/codetrace_backend/storage.py`.
- Startup checks SQLite integrity, migration records, required tables/columns, and foreign-key relationships. Corrupt files are preserved for deliberate recovery; no silent nonpersistent fallback exists.
- Connections enable foreign keys and secure-delete. Mutations use bounded transactions; each operation closes its own connection. The private database is created with mode 0600 inside a user-owned 0700 directory.

The registry stores a canonical root, display name, root/Git filesystem identity, exclusions/limits, and metadata timestamps. The selected repository references its registry row through a foreign key with `ON DELETE SET NULL`. Deletion removes that registration/configuration, clears a matching selection, and cascades its review jobs/findings and index metadata/jobs. No repository files or Git data are deleted. Backup copies retain older metadata until removed separately.

Root and Git metadata identity are checked again when reading. A missing/replaced directory stays listed as metadata but cannot be inspected until restored or explicitly re-registered. Git worktree metadata can legitimately be outside the worktree; its resolved identity is recorded, while source reads remain confined to the registered root.

## Upgrade from 2A

Stop the old service, update/install the locked environment, then start using the same data directory. Version 2A has token/discovery/lock files but no repository database; the first current start creates schema 9. The access token remains valid. Browser sessions are recreated after restart.

```sh
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage2a
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage2a
```

If no service is running, skip the stop command. Do not delete private state as an upgrade shortcut.

## Upgrade from schema 1

Stop the old service, run the locked backend setup, and restart with the same private data directory. The 0.6.0 service creates a private `.v1.<identifier>.bak` before adding `jobs`, `findings`, feedback and retention in one transaction. Registrations, settings, active selection, and the access token are preserved. Schema records become `[1, 2, 3]`. A failed migration rolls back and retains its safety backup; an older schema-1 binary rejects a schema-2 database rather than downgrading it.

`jobs` stores a review request's repository/scope/paths, limits/exclusions, fingerprint/base reference, lifecycle stages/status, timestamps, hashed idempotency key and request identity, retry parent, cancellation flag, safe errors, and result summary/limitations/counts. `findings` stores UUIDs, fingerprints, static explanatory text, paths, validated ranges, and unknown source attribution. Full file contents and diffs are transient only. Findings are atomically committed with completion; cancelled/failed/interrupted work stores no partial result.

Foreign keys cascade repository → jobs → findings. Retry parent references use `ON DELETE SET NULL`. The queue and repository indexes support bounded lookup; one claim transaction permits one running review across repositories. Queue/storage caps are 100 pending and 1,000 retained jobs. Listing/cancel/retry and filtered history/feedback/retention/deletion controls are implemented through 4C.

Startup changes running reviews to interrupted (or cancelled when cancellation was already requested). Queued work resumes and rechecks its captured fingerprint. Completed jobs/findings retain IDs across restart. Graceful stop waits for cooperative checkpoints and preserves queued work. Removing a registration can discard results from an in-flight worker; its final transaction never recreates deleted rows.

## Manual backup

Stop the service first, then run:

```sh
backend/.venv/bin/codetrace-server backup --data-dir /tmp/codetrace-stage2b
```

The command takes the same process lock used by startup; it refuses to run against that data directory while the CLI-managed service is active. It uses SQLite's backup API and prints only the resulting file path. Backups are named `codetrace.sqlite3.v<version>.<identifier>.bak`, created with mode 0600, and retained until the owner removes them. Schema-2/3 backups include registration paths/settings and review metadata/findings (plus schema-3 feedback/policy), not access-token contents or full source. There is no backup HTTP endpoint.

Automatic pre-migration backups use the same method and stay available after a migration failure. A failed backup aborts migration rather than upgrading without the safety copy. Keeping backups on the same disk protects against a bad migration, not disk failure; additional copies are the owner's responsibility.

## Rollback and recovery

There are no automatic destructive down-migrations. Stop the service and keep the current database plus any journal/WAL sidecars before recovery. Use a known-good backup with the compatible CodeTrace code version, preserve private file/directory permissions, and restore only the database file while the service is stopped. Do not copy one live SQLite main file over another; the provided backup command produces a consistent standalone copy.

A practical recovery sequence is: stop, make an independent copy of the current state, identify the backup/schema version, restore that backup as `codetrace.sqlite3`, verify mode 0600, and start a compatible build. Startup revalidates schema and root identities. Restoring a schema-2 backup also restores its older registrations/selection and review records; a v1 backup predates reviews. It does not restore repository files or credentials. A failed integrity/identity check requires deliberate investigation rather than deleting the failed database.

Secure-delete does not erase independent backups, filesystem snapshots, or editor caches. Registration removal leaves backup copies intact. Delete those copies separately when their data should no longer be retained.

References: [Python SQLite backup and transaction API](https://docs.python.org/3/library/sqlite3.html), [SQLite PRAGMA reference](https://www.sqlite.org/pragma.html).

## Schema 3 history controls

Backend 0.6.0 migrates schema 1/2 to 3 with the existing private pre-migration backup/transactional rollback flow. `finding_feedback` references findings with ON DELETE CASCADE; `history_retention` holds one global policy row. Upgrade preserves original jobs/results and defaults both policy limits to null (automatic pruning disabled). Startup validates both tables and the required policy singleton.

Deletion of a terminal job cascades findings/feedback and removes its idempotency key. Surviving retry children retain results and become `retry_of: null`. Queued/running jobs are rejected individually and preserved during bulk/prune operations. Metadata deletion never removes registered roots/source/Git state. Feedback writes, deletion and worker claims use transactions to prevent orphan/recreated rows.

Age/count retention is opt-in and global; the worker prunes at startup and periodically between jobs, with manual pruning through the same store operation. Counts/order, timestamp filters, hard capacity, confirmation and backup semantics are documented in the [API reference](api.md) and [4C walkthrough](stage-4c.md). Independent pre-upgrade/offline backups can retain deleted ratings/history; no automatic backup deletion or forensic-erasure guarantee is provided.

## Schema 4 provider metadata

Backend 0.7.0 uses an additive migration: provider defaults to deterministic; nullable provider-options JSON holds explicit local-model configuration; a nullable provider-stage overlay records waiting_for_model. Existing generic stage values remain valid. The API exposes the effective stage, and completion/recovery clear the overlay. No history tables are rebuilt. Existing backups, transactional rollback and identity/foreign-key checks apply; prior jobs/findings/ratings/retry links/idempotency keys remain intact.

Provider/result metadata is retained, while raw prompts/responses/thinking and dedicated source/diff snapshots are not. Validated model finding text can quote source, so it is covered by existing history deletion/retention and independent backup disclosure. Retry preserves provider options and captures fresh saved inputs. See the [5A walkthrough](stage-5a.md).

## Schema 5 Python index

Backend 0.8.0 creates `index_jobs`, `repository_indexes`, `indexed_files` and `indexed_symbols`, with foreign keys, queue/repository indexes and a symbol-name lookup index. The migration only creates new tables/indexes; existing review constraints, records, results, feedback, retention and keys remain. A schema-4 database receives a private pre-upgrade backup, with the existing transactional rollback and startup validation.

`index_jobs` retains explicit options/exclusions, status/stage/progress, retry links, hashed idempotency keys and safe result/error metadata. Both job tables share transactional FIFO claims, one running worker and a combined 100-pending/1000-total cap. Review-history retention acts on review jobs only; index clear is separate.

`indexed_files` stores repository-relative path, source hash, extractor version, summary, imports and syntactic call candidates; `indexed_symbols` stores bounded function/class names and ranges. No full source, comments, literal/default values, docstrings or ASTs are retained. UTF-8 names and paths can still be sensitive metadata. The source is the saved worktree, not a staged review snapshot.

A candidate generation is built in memory. On completion, one transaction removes obsolete paths, replaces changed metadata, retains unchanged rows, publishes the generation and finishes the job. Foreign keys cascade obsolete symbols. Failure/cancellation/interruption preserves the old generation. Queued jobs resume with then-current saved files; running jobs are interrupted on restart. Stored generations are historical; no watcher/live freshness guarantee exists.

Index clear refuses pending jobs, then deletes that repository's metadata/generation/finished index jobs and keys. Review results/ratings and source/Git state stay intact. Removing a registration cascades both metadata families. Backup restoration restores the metadata and jobs recorded in that backup; backups are not erased by normal clear/history operations. See [6A walkthrough](stage-6a.md) and [API reference](api.md).


## Schema 6 search and context

Backend 0.9.0 adds nullable `jobs.context_options_json` and `indexed_terms(repository_id, path, term, frequency)`, keyed by repository/path/term with a term lookup index and file foreign-key cascade. No review table is rebuilt. Schema-5 upgrades create a private pre-migration backup and preserve review IDs/results/feedback, retention, index generations and submission keys. Legacy jobs default to diff-only; normalized default requests retain their previous idempotency identity.

Identifier terms are casefolded AST names, limited to 256 distinct terms per file, 64 characters per term and frequency 1–100,000. Comments and literal/default/docstring values are excluded. The extractor version changes, so the next explicit refresh re-extracts older files to populate terms; migration does not read repository source. Existing file/symbol metadata stays searchable with a refresh notice. Changed/deleted files and index clear cascade terms. Review retention remains separate from index data.

Expanded reviews retain requested options plus context references: relative paths, hashes, source scopes, ranges, candidate reasons, generation IDs, omissions, limits and completion-time staleness. Raw snippets, preview payloads and model prompts are transient. Validated model finding text can still quote source and remains subject to history deletion/retention. Backups can retain metadata and finding text independently. See the [6B guide](stage-6b.md).


## Schema 7 provenance metadata

Backend 0.10.0 adds `provenance_labels` and `provenance_events`, each with a repository foreign key (ON DELETE CASCADE) and a repository/snapshot index. Labels contain an ID, repository/scope/selected paths, exact snapshot/file hashes, path, optional changed after-side range, user-label kind, timestamp and a unique normalized target key. Repeating an identical target/kind returns the original label. Opposite/overlapping labels remain separate and resolve conservatively. Events contain only normalized bounded metadata and mapping status/notes; there is no public event-ingestion route or real adapter in 7A. Synthetic fixtures are explicitly identified.

Schema-6 upgrade creates a private consistent backup and runs additive table/index creation. Review tables/results/feedback, request keys, context options, retention and index metadata are preserved; no review table is rebuilt. The migration test exercises those records through the API before and after upgrade.

Labels/events do not reference review jobs or index generations. Review retention/history deletion and index clear leave them intact. There is no automatic provenance retention; both stores are capped at 500 entries per repository. Labels can be deleted individually, and removing a registration cascades labels/events. Backups can retain older records. Source, diff, prompts, transcripts, raw session IDs and free-text notes are not accepted as label/event payloads. Returning to an identical fingerprint can expose historical labels again; content binding is not edit lineage. See the [7A guide](stage-7a.md).


## Backend 0.11.0 inspection-only changes

Checkpoint 7B.1 retains schema 7 and adds no table/migration or capture setting. Adapter assessments are built-in dated metadata. Supplied hook examples are processed in memory and never inserted into provenance_events, labels or jobs. The existing fixture-only insertion guard remains; no public ingestion API is added. Upgrading an existing schema-7 data directory preserves the same database and stored IDs/results. See the [7B.1 guide](stage-7b-1.md).

## Backend 0.12.0 disposable lab storage

7B.2 preparation keeps the backend at schema 7. The standalone lab has its own private observations.sqlite3 outside registered repositories and service data. It stores at most 100 pre/post metadata observations (hashed IDs, phase, tool, supplied model, time, file-state/hash and response-presence flag), plus bounded diagnostic categories/counts. It contains no source, diff, raw payload, command/output, prompt, transcript or API token. Workspace identity/path and synthetic seed source live in the separate private lab directory.

This is experimental validation state, not a migration or provenance_events ingestion path. Backend backup/retention/deletion does not manage it. Stop the lab session and remove only its owned files to discard it; deleting the lab before removing active project-local hook configuration would leave broken callback commands. The [7B.2 guide](stage-7b-2.md) describes the inactive default and scoped cleanup. SQLite journaling, open processes and independent Codex session storage remain separate retention considerations.

## Backend 0.13.0 historical comparison

7C.1 keeps schema 7 and adds no persisted comparison table, key or job. Two completed review rows and their bounded findings are read within one transaction; comparison groups and computed_at exist only in the response. Original jobs/findings/feedback/labels are unchanged. Retention and deletion continue to own review lifetime: a comparison already returned is historical, while a later request for a deleted run returns JOB_NOT_FOUND. Unavailable current repository files do not prevent retained-history comparison. See the [comparison guide](stage-7c-1.md).


Dashboard/extension 0.9.0 consume these transient comparisons in 7C.2. Pins and view filters are client memory, not database rows or retention policy. No schema/version change is needed. Explicit history refresh/local mutations invalidate the displayed comparison; later reads observe external deletion. Source evidence is requested separately using original saved-run preconditions. See the [client walkthrough](stage-7c-2.md).


## Backend 0.14.0 offline evaluation foundation

8A.1 retains schema 7 and adds no evaluation table/migration. The versioned synthetic dataset and labels are packaged resources; evaluations run synchronously through shared services without reading/writing the service database or review queue. Temporary synthetic indexes/worktrees are deleted per case. Optional private JSON exports are independent files, outside review retention, registration cascades and service backups. Existing data/IDs are unchanged by a 0.13.0 → 0.14.0 upgrade.

Persistent evaluation datasets/jobs/runs with shared API lifecycle are the next checkpoint, 8A.2. No offline export is silently imported into existing history. See the [8A.1 guide](stage-8a-1.md) and [evaluation protocol](evaluation.md).


## Schema 8: persistent evaluations

Backend 0.15.0 adds `evaluation_datasets(sha256, id, version, manifest_json, created_at)` and `evaluation_jobs` with a foreign-key reference to the pinned manifest, lifecycle/stage/split/options, evaluator/policy versions, progress, request/idempotency hashes, retry parent, cancellation, timestamps, safe errors and result JSON. No existing review/index/provenance table is rebuilt. Schema-7 upgrade creates a private `.v7.*.bak` and preserves prior data/token; older binaries reject schema 8 rather than downgrade it.

The manifest is inserted atomically with its first queued job. It contains source-free public corpus metadata, labels and anchors; raw before/after code remains packaged fixture data. The worker requires the original dataset hash/version and evaluator configuration before running. Reports are typed, bound to the job/manifest and checked against aggregate counts before persistence. The complete response, including pinned metadata, stays within 4 MiB; oversized/invalid results fail without a stored report. Lists omit result JSON from their SQL projection.

Evaluation, review and index tables participate in one FIFO claim/capacity transaction: maximum 100 queued/running and 1,000 retained jobs combined. At most 100 dataset manifests are retained. Evaluation progress/final reports persist; restart preserves queued work and marks running work interrupted or previously requested cancellation as cancelled. There is no automatic per-case resume or evaluation retention policy.

Review clear/prune, index clear and repository removal leave evaluations intact. `DELETE /api/v1/evaluations/{id}` refuses queued/running work, removes a terminal row and its key/report, sets child retry_of links to null, then deletes its manifest only when no evaluation references it. Bundled source stays installed; independent backups/exports can retain prior data. The [8A.2 walkthrough](stage-8a-2.md) covers startup/upgrade, saved reports, lifecycle and deletion.


## Schema 9: evaluation case judgments

Backend 0.16.0 adds `evaluation_judgments(evaluation_id, case_id, revision, decisions_json, updated_at)`, with composite primary key and a foreign-key cascade from evaluation_jobs. An upgrade from schema 8 creates a private `.v8.*.bak`; existing manifests/options/results/keys and unrelated tables are preserved. Older option/report JSON defaults to no model/default context/full split. Default request identity preserves 0.15.0 deterministic idempotency keys. Queued old-evaluator jobs fail explicitly instead of being silently reinterpreted.

Judgments are separate from immutable reports. Each save/clear checks the current revision in one write transaction and increments it. Clear retains JSON null plus a revision tombstone, preventing stale zero-revision replay after a later edit. This is the current judgment state, not a full decision history. GET detail validates stored decisions against original finding/issue identities and returns aggregate human scoring only when all eligible cases are decisively judged. A complete job plus judgments stays within the 4 MiB response bound. Corrupt decisions return EVALUATION_UNAVAILABLE; no silent reset occurs.

Evaluation deletion cascades judgments/tombstones. Registration removal, index clear and review retention do not delete them. Independent backups/exports remain. Synthetic source evidence is read from the exact installed bundle on explicit request and is not copied into this table. Related model evaluation uses an entirely disposable private database/index, removed with the temporary case resources. Per-case persisted context metadata does not preserve source excerpts or expose a live generation handle.

## Evaluation comparison reads (8B)

Backend 0.17.0 keeps schema 9. No comparison table, migration or automatic backup is added for an existing schema-9 database. Completed 0.16.0 reports remain readable; already queued jobs pinned to an older evaluator fail explicitly and require retry. Comparison never changes original report JSON, submission keys, judgments, retention, index generations or provenance.

The shared evaluation row reader accepts an existing connection. Comparison starts one read transaction and loads both manifests/reports and both sets of judgment revisions before releasing it. A concurrent write may wait for the read snapshot to finish; the response is internally coherent and the next comparison sees committed deletion/edits. Current revisions are observation metadata, not a complete judgment audit history. Missing/corrupt/incompatible data produces safe errors; no partial comparison or automatic repair is returned. Compact comparison output is subject to the existing 4 MiB response bound and the corpus's 100-case cap. Independent JSON exports outlive service data deletion.

## 1.0.0 release compatibility

The release retains **API 1/schema 9**. Upgrading 0.17.0 adds no schema migration or automatic backup; completed reports, keys, labels, feedback, index metadata and token remain valid. Evaluations record the backend version, so cross-version comparisons disclose it. Work queued under an older evaluator requires explicit retry if its pinned version is incompatible. Follow the stopped-service backup/recovery procedure above and [release installation guide](install-bundle.md); never delete state to make an upgrade appear successful.
