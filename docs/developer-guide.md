# A new developer's guide to CodeTrace

CodeTrace answers: **what changed in this saved Python snapshot, what evidence supports a review finding, and can I inspect the same result in my editor later?** It is a local developer tool, not a hosted pull-request bot. Its MVP is deliberately bounded: one deterministic rule, optional local-model suggestions, checked evidence, persistent workflows, useful Python metadata and reproducible evaluations.

## Start with one review

Follow the [synthetic demo](demo.md). The dashboard submits a repository ID, saved scope, fingerprint and reviewer options. FastAPI validates access/input and commits a queued job. One worker claims it, recollects inputs, runs the reviewer and validates locations before atomically publishing findings. The browser polls the job; VS Code and CLI can open the same UUID. No client implements a separate Git reader.

```mermaid
sequenceDiagram
    participant Client as Dashboard / editor / CLI
    participant API as Local API
    participant Store as SQLite
    participant Worker
    participant Reader as Git reader
    Client->>API: Submit saved scope and fingerprint
    API->>Store: Commit queued job
    API-->>Client: Stable job UUID
    Worker->>Store: Claim oldest eligible job
    Worker->>Reader: Recollect with input precondition
    Worker->>Worker: Analyze and validate evidence
    Worker->>Store: Atomically retain result
    Client->>API: Open job / finding evidence
    API->>Reader: Check fingerprint before source read
    API-->>Client: Retained finding and fresh evidence, or stale refusal
```

Staged means the Git index snapshot. Unstaged means saved worktree changes relative to that index. Untracked source is read only after explicit selection. Unsaved editor buffers are excluded. A fingerprint binds inputs; a finding UUID identifies retained evidence. A finish-time freshness observation is historical, so opening source always checks again.

## Where code lives

| Directory | Responsibility |
| --- | --- |
| `engine/src/codetrace/` | Git snapshots, path/content bounds and file policy; no UI or model runtime. |
| `backend/src/codetrace_backend/` | FastAPI/auth/lifecycle, SQLite stores/migrations, job worker, reviewers, indexing/context, provenance and evaluations. |
| `dashboard/src/` | React workspaces and typed shared-API state; generated schema types under `shared/`. |
| `extension/src/` | Native VS Code trees/commands, checked read-only documents and HTTP client. |
| `scripts/` | Explicit setup, synthetic demo, contract generation, verification and release build. |
| `docs/decisions/` | Design tradeoffs and invariants; stage guides preserve historical checkpoints. |

Read [architecture](architecture.md) before changing services, [API](api.md) before client contracts, and [database operations](database.md) before persistence. The shared worker handles review/index/evaluation jobs through one FIFO. Queued work survives restart; interrupted active work requires explicit retry. Cancellation is cooperative and durable. Idempotency keys prevent duplicate submissions, but clients do not silently retry mutations.

## Concepts that must stay separate

Review feedback is a usefulness signal. Evaluation judgments assign model findings to known synthetic issues. Source labels are explicit self-reports about an exact change. Reviewing model identity does not identify who wrote the code. Comparing retained findings produces candidate groups, not verified fixes. Comparing evaluation quality requires compatible inputs and scoring methods.

The index retains hashes and bounded AST/search metadata, not full source. Related context is optional and rechecked; it cannot authorize a finding outside supplied changed lines. Model output is untrusted and validated. Stored finding text can still quote source. See [privacy](privacy.md) for the retention boundary.

## Make a change

Prepare the three components using the root README. Follow the nearest existing service/store/client pattern, add meaningful unit/integration coverage, regenerate shared types for schema changes, and update affected docs. Run `sh scripts/check-project.sh --browser`; run the isolated native host for editor behavior. A short [contributing guide](../CONTRIBUTING.md) describes this workflow.

The biggest remaining product work is broader independently labelled evaluation, more deterministic checks/languages, and an actually validated opt-in agent adapter. None is implied by the 1.0 local MVP. Do not enable hooks, infer authorship, or claim production model accuracy from the existing draft corpus.
