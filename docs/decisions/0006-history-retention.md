# Local feedback and opt-in terminal history retention

Status: accepted for checkpoint 4C.

Keep original completed review results immutable. Store one explicit rating per finding with an update timestamp in a separate schema-3 table. Last successful write wins for the single local user; a missing row is not rated, while unresolved is an explicit rating. No free text/source comments are collected. Feedback is not evaluation ground truth. Clients fetch ratings separately and explicitly refresh after changes from another client.

Use SQLite foreign keys and transactions for job → findings → feedback cascades. Deletion clears submission keys, detaches surviving retry children with ON DELETE SET NULL, and never removes registration/source/Git files. Reject deletion of active jobs; bulk deletion/pruning only target terminal states. Serialise selection/deletion against feedback writes and worker claims. Backups and already opened documents remain independent.

Automatic retention is disabled by default, including upgrades. A global policy can set an age and/or maximum finished count; delete the union of expired and excess terminal jobs, newest-first by finish/creation/ID. The worker runs maintenance at startup and about every minute between jobs. This avoids another process/timer owner and keeps maintenance outside source collection. Manual prune uses the same implementation. Enabling a policy requires a clear UI confirmation or CLI --yes; saving policy does not synchronously prune. The existing 1,000-total-job cap remains, so policies should leave headroom for new submissions.

Use existing offset pages, adding scope and aware created-time bounds to repository/status filters. Count/items share one read transaction, while changes between pages can move offsets. Latest data requires refresh. Both clients offer history pages, explicit ratings, confirmed deletion, and global retention controls through the shared API; no client database is introduced.

Schema migration preserves jobs/results and creates a private pre-upgrade backup. Startup validates the feedback table and singleton policy row. No raw source/diff/prompt storage is introduced. Deletion makes no forensic-erasure guarantee.

References checked: [SQLite foreign keys and delete actions](https://www.sqlite.org/foreignkeys.html) and [React effect cleanup for fetching](https://react.dev/reference/react/useEffect).
