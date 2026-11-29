# Durable review jobs and one deterministic rule

Status: accepted for checkpoint 4A.

Use schema-2 SQLite jobs/findings plus one in-process asynchronous worker. Commit a queued row before dispatch; claim work in an immediate transaction and permit one running row. The existing CLI process lock remains the supported single-service boundary. No broker, cloud queue, or repository-code execution is required.

Submission collects bounded inputs to capture a scope fingerprint, but persists no source. Before executing, the worker recollects the same scope/explicit untracked paths with that fingerprint as a precondition. Changed queued inputs fail transparently. Named execution stages remain separate from status; finding validation and result persistence finish atomically. Cancellation requested before the final transaction wins over successful completion.

Queued work survives restart and resumes with preconditions. Formerly running work becomes interrupted and requires explicit retry; persisted cancellation becomes cancelled. Graceful shutdown signals cooperative cancellation, waits for owned work, and leaves queued rows intact. Cancellation is checked between Git commands/files and during AST traversal; an active Git command can take its existing 15-second timeout. Parsed input is bounded but parsing is not OS-isolated.

Idempotency keys are optional request headers, hashed at rest and bound to normalized request fields plus any retry parent. The same key/body returns the original job independently of later disk edits; a different body conflicts. Keys expire when their jobs are removed. Retry always creates a linked new job from current saved inputs using the parent's scope/paths, rather than silently re-running a terminal row.

PY001 flags newly introduced bare exception handlers with a single pass body. Before/after ASTs, exact added lines, scoped baseline counts, and independent path/range/AST validation keep evidence explainable. This remains a conservative heuristic, with explicit parse/skip/bound/move limitations. Findings are warnings with unknown source attribution; no model or authorship detector is involved.

Persist only metadata, static finding text/locations/fingerprints, skips, and safe errors. Completion rechecks inputs and records staleness as of that time; later source edits require a new comparison. Repository removal cascades jobs/findings without deleting files, and the dashboard confirmation discloses that behaviour. Queue/job caps bound this foundation; richer retention/history controls follow in 4C.

References checked: [Python 3.11 asyncio tasks/cancellation](https://docs.python.org/3.11/library/asyncio-task.html), [Python AST](https://docs.python.org/3/library/ast.html), and [SQLite transactions](https://www.sqlite.org/lang_transaction.html).
