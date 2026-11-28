# Local database operations

The backend initialises `codetrace.sqlite3` in its configured private data directory before publishing service readiness. Schema version 1 stores repository registrations and the shared active selection. Source, diffs, prompts, jobs, and findings are not stored by checkpoint 2B.

## Schema and migration contract

- The database uses a CodeTrace application ID, `PRAGMA user_version`, and a `schema_migrations` ledger. Startup rejects an unrecognised application/schema or a newer schema; it does not replace or downgrade it.
- Initial schema creation and every pending migration run inside one explicit transaction. A failed migration rolls back statements and version changes. Previously stored registrations remain intact.
- Before upgrading an existing nonzero schema, the service creates a consistent private SQLite backup. Initial empty-state creation does not need a backup. Migration SQL is versioned in `backend/src/codetrace_backend/storage.py`.
- Startup checks SQLite integrity, migration records, required tables/columns, and foreign-key relationships. Corrupt files are preserved for deliberate recovery; no silent nonpersistent fallback exists.
- Connections enable foreign keys and secure-delete. Mutations use bounded transactions; each operation closes its own connection. The private database is created with mode 0600 inside a user-owned 0700 directory.

The registry stores a canonical root, display name, root/Git filesystem identity, exclusions/limits, and metadata timestamps. The selected repository references its registry row through a foreign key with `ON DELETE SET NULL`. Deletion removes only that registration/configuration and clears a matching selection. No repository files or Git data are deleted. Future job/history/index tables must introduce their own tested retention/deletion rules.

Root and Git metadata identity are checked again when reading. A missing/replaced directory stays listed as metadata but cannot be inspected until restored or explicitly re-registered. Git worktree metadata can legitimately be outside the worktree; its resolved identity is recorded, while source reads remain confined to the registered root.

## Upgrade from 2A

Stop the old service, update/install the locked environment, then start using the same data directory. Version 2A has token/discovery/lock files but no repository database; the first 2B start creates schema 1. The access token remains valid. Browser sessions are recreated after restart.

```sh
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage2a
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage2a
```

If no service is running, skip the stop command. Do not delete private state as an upgrade shortcut.

## Manual backup

Stop the service first, then run:

```sh
backend/.venv/bin/codetrace-server backup --data-dir /tmp/codetrace-stage2b
```

The command takes the same process lock used by startup; it refuses to run against that data directory while the CLI-managed service is active. It uses SQLite's backup API and prints only the resulting file path. Backups are named `codetrace.sqlite3.v<version>.<identifier>.bak`, created with mode 0600, and retained until the owner removes them. They include registration paths and settings, not access-token contents. There is no backup HTTP endpoint.

Automatic pre-migration backups use the same method and stay available after a migration failure. A failed backup aborts migration rather than upgrading without the safety copy. Keeping backups on the same disk protects against a bad migration, not disk failure; additional copies are the owner's responsibility.

## Rollback and recovery

There are no automatic destructive down-migrations. Stop the service and keep the current database plus any journal/WAL sidecars before recovery. Use a known-good backup with the compatible CodeTrace code version, preserve private file/directory permissions, and restore only the database file while the service is stopped. Do not copy one live SQLite main file over another; the provided backup command produces a consistent standalone copy.

A practical recovery sequence is: stop, make an independent copy of the current state, identify the backup/schema version, restore that backup as `codetrace.sqlite3`, verify mode 0600, and start a compatible build. Startup revalidates schema and root identities. Restoring a backup also restores its older registrations/active selection; it does not restore repository files or credentials. A failed integrity/identity check requires deliberate investigation rather than deleting the failed database.

Secure-delete does not erase independent backups, filesystem snapshots, or editor caches. Registration removal leaves backup copies intact. Delete those copies separately when their data should no longer be retained.

References: [Python SQLite backup and transaction API](https://docs.python.org/3/library/sqlite3.html), [SQLite PRAGMA reference](https://www.sqlite.org/pragma.html).
