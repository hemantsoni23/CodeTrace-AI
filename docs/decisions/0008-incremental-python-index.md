# Decision 0008: bounded incremental Python index

Status: accepted for checkpoint 6A, 30 November 2026.

## Context

CodeTrace needs Python structure and a reusable index before adding related-context retrieval. Existing reviews must remain runnable without whole-repository indexing. The schema-4 jobs table intentionally constrains review jobs; replacing it would put persisted review history, feedback and idempotency at risk.

## Decision

Use the standard-library [Python AST](https://docs.python.org/3.11/library/ast.html) to extract functions, async functions, classes, lexical enclosing names, imports and syntactic call candidates. Include decorator-to-end ranges and the definition line. Parse in memory; retain metadata and SHA-256 content hashes, not source text, comments, defaults, docstrings, literal values or full ASTs. Imports are never executed, and candidate names are not a resolved call graph.

Schema 5 creates separate index job/file/symbol/generation tables without rebuilding existing tables. Both job kinds share the existing single worker, FIFO selection and global capacity. Index endpoints have a separate namespace so existing review clients and history policies keep their meaning. Readiness/status advertises the indexing capability; API version remains 1.

Each index refresh enumerates tracked Python paths through the shared hardened Git reader, plus at most 20 explicitly selected untracked paths. Privacy/generated exclusions apply. Source is the saved worktree, independently of staged/unstaged review scopes. Bounds cover manifest size, eligible files, per-file/total bytes, metadata size, extraction counts and execution time. This runs only on an explicit request; there is no filesystem watcher or indexing prerequisite for review.

Safe reads use directory-relative [os.open](https://docs.python.org/3.11/library/os.html#os.open), no-follow flags, regular-file checks and bounded reads. Root/Git identities are checked through the existing registration service. File hashes are rechecked before publication. Unchanged content/parser-version metadata is reused; changed/new paths are parsed and only changed/removed metadata rows are replaced. Rename handling is remove/add. The extractor version includes Python major/minor because parser support can differ.

Build a candidate generation in memory, then publish metadata and job completion in one transaction. Cancellation, timeout, changed inputs, shutdown or failure leave the previous completed generation available. Restart interrupts running jobs and resumes queued jobs against then-current saved inputs. Missing, conflicted, non-text or oversized files clear obsolete symbols and expose skip metadata; invalid syntax exposes a parse error. Partial/truncated generations are explicit. Returned metadata is historical and does not claim live freshness.

## Consequences

The dashboard and CLI can start/poll/cancel/retry jobs, inspect file structure and clear repository index data. Clear is separate from review-history retention and requires no active index job. Registration deletion cascades both kinds of metadata. Backups are independent. Index metadata includes identifier/module names and relative paths, which can be sensitive even without source.

Definitions and call names are bounded syntactic information; assignments, parameter symbols, runtime dependencies, alias resolution, inheritance resolution and a complete call graph are outside this checkpoint. Lambda/comprehension calls use their enclosing named definition as a container. No semantic-equivalence claim is made. UTF-8 source and filenames are required. Parsing uses the running backend's Python grammar and is not a sandbox against same-user malware.

6B adds filename/symbol/lexical search, freshness-checked source retrieval and selected AST/related review context. No source is passed from this index to a model in 6A, and no vector database is introduced.
