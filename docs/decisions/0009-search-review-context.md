# 0009: bounded metadata search and explicit review context

Status: accepted for checkpoint 6B, 1 December 2026.

## Context

Stage 6A retains syntax metadata without source. Reviews need explainable context beyond a diff while preserving a usable baseline, saved-snapshot evidence boundaries, privacy and incremental reuse. A whole-repository parse or vector service should not be a prerequisite for a first review.

## Decision

Add parameterized SQLite search over filenames, definitions and bounded casefolded AST identifier frequencies. Report heuristic scores/reasons and historical generation/hash identity; do not call these resolved dependencies or full-text search. Schema 6 adds term rows and nullable review-context options without rebuilding review tables. Default diff-only requests preserve legacy idempotency identity. An extractor-version change triggers identifier population on the next explicit refresh.

Source retrieval is a separate authenticated, bounded index-member operation. Revalidate registered roots/current policy/generation/hash, use the existing no-follow reader and return only an ephemeral numbered excerpt. Explicit indexed untracked source can be opened; automatic related retrieval only uses currently tracked files. Freshness is a point-in-time observation.

Offer diff-only, snapshot AST and related modes explicitly. AST expansion needs no index and uses the selected after-side, including staged content. Related mode ranks candidate names/identifier overlap, excludes changed snapshot paths, rechecks candidate source and labels worktree scope. Share one model-input byte budget with visible omissions/fallback, probe/read/count/deadline bounds and no provider substitution. Keep related payloads separate from changed-file evidence. Finding validation continues to require supplied changed after-side locations overlapping added lines.

Expose a model-free preview through the same selector used by model jobs. Preview creates no job and pins no future input. Persist only options and selection references/reasons/omissions, with a separate related-source completion check. Raw source/prompt/context remains transient, while validated model finding text can quote source under existing history controls.

## Consequences

The dashboard/CLI can inspect exact selected context without model setup; VS Code offers native indexed search and context choices for model submissions. Missing/stale index or parse failures degrade visibly to available AST/diff. Budget sharing can reduce changed-line coverage compared with diff-only; requested and effective modes can differ. Dynamic Python, aliases and runtime dependencies remain unresolved. Ranking quality is not measured by fixture success; labelled comparisons belong to evaluation work. Search does not include comments/literal text, and no vector dependency, source cache, watcher or agent hook is added.

The [API reference](../api.md), [6B walkthrough](../stage-6b.md), [privacy](../privacy.md) and [database guide](../database.md) describe current contracts and operational limits.
