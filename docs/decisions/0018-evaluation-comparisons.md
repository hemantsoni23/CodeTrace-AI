# 0018: compare retained evaluation snapshots with explicit scoring methods

Status: accepted for Stage 8B, 19 December 2026.

## Context

Evaluation runs can differ in selected cases, model/context settings, execution coverage and judgment completeness. Comparing raw precision values across deterministic exact-rule scoring and human model judgments would hide different methods. Separate reads could also mix old and new decisions during a concurrent edit or deletion.

## Decision

Read both original reports and their current case-judgment revisions through one SQLite transaction. Require identical pinned dataset manifests and selected cases; reject different reader limits or available snapshot hashes. Do not intersect subsets. Terminal partial reports may expose structural metrics while quality deltas remain withheld. Compare compact summaries and per-case metadata without loading source, models or installed datasets.

Report signed candidate-minus-baseline metrics, configurations, recorded environment and actual model/context identities. Quality deltas require complete results and the same scoring policy: deterministic_proxy/exact_rule_anchor_v1 or human_judgment/human_issue_assignment_v1. Undefined denominators stay null, and missing/uncertain human decisions remain unscored. Cross-method comparisons show each side's available scores without subtracting them. No semantic finding matcher or automatic model ranking is introduced.

The API is a read, not a queued/persisted comparison. Reuse the 4 MiB full-response bound and 100-case dataset bound. Dashboard pins survive browsing; refresh/local mutations invalidate the report, and cancelled/obsolete requests cannot restore it. Explicit exports contain the comparison snapshot and judgment revisions; they remain independent of later deletion.

## Consequences

Same-case model/context observations are reproducible from retained metadata without rerunning inference. They do not isolate causal effects, establish independent accuracy or make timing statistically significant. Current judgment state is not a full audit trail. Cross-run comparison does not change schema 9, immutable reports, queue capacity, source evidence or retention. Corrupt/missing/incompatible state fails safely. Broader release-readiness checks remain Stage 9 work.
