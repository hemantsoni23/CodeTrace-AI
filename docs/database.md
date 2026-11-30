# Local database operations

The backend initialises `codetrace.sqlite3` in its configured private data directory before publishing service readiness. Schema version 1 introduced registrations and shared selection. Schema **2** added persistent review jobs and findings; schema **3** added explicit feedback/retention and current schema **4** adds provider configuration and waiting-state metadata. Full source, diffs, prompts, raw exception text, and token values are not stored.

## Schema and migration contract

- The database uses a CodeTrace application ID, `PRAGMA user_version`, and a `schema_migrations` ledger. Startup rejects an unrecognised application/schema or a newer schema; it does not replace or downgrade it.
- Initial schema creation and every pending migration run inside one explicit transaction. A failed migration rolls back statements and version changes. Previously stored registrations remain intact.
- Before upgrading an existing nonzero schema, the service creates a consistent private SQLite backup. Initial empty-state creation does not need a backup. Migration SQL is versioned in `backend/src/codetrace_backend/storage.py`.
- Startup checks SQLite integrity, migration records, required tables/columns, and foreign-key relationships. Corrupt files are preserved for deliberate recovery; no silent nonpersistent fallback exists.
- Connections enable foreign keys and secure-delete. Mutations use bounded transactions; each operation closes its own connection. The private database is created with mode 0600 inside a user-owned 0700 directory.

The registry stores a canonical root, display name, root/Git filesystem identity, exclusions/limits, and metadata timestamps. The selected repository references its registry row through a foreign key with `ON DELETE SET NULL`. Deletion removes that registration/configuration, clears a matching selection, and cascades its jobs/findings. No repository files or Git data are deleted. Backup copies retain older metadata until removed separately.

Root and Git metadata identity are checked again when reading. A missing/replaced directory stays listed as metadata but cannot be inspected until restored or explicitly re-registered. Git worktree metadata can legitimately be outside the worktree; its resolved identity is recorded, while source reads remain confined to the registered root.

## Upgrade from 2A

Stop the old service, update/install the locked environment, then start using the same data directory. Version 2A has token/discovery/lock files but no repository database; the first current start creates schema 4. The access token remains valid. Browser sessions are recreated after restart.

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
