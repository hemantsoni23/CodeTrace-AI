# 0017: explicit model evaluation and separate human judgments

Status: accepted for Stage 8A.3, 13 December 2026.

## Context

The deterministic scorer recognizes a specific rule/version/path/range tuple. Generic LLM001 findings can describe different issues at the same location. Treating those coordinates as true positives would produce unsupported model-quality claims. Local inference also needs bounded smoke tests and a record of the actual context/model identity.

## Decision

Keep the offline deterministic CLI and exact proxy policy. Extend persistent evaluation options with explicit local-model settings, production context modes and optional bundled case IDs. The runner uses disposable Git workspaces and, for related mode, a separate disposable production index. It never retrieves registered source. Record per-case observed identity/context, stop on observed identity drift and retain structural metrics while automatic model quality stays null.

Add schema 9's per-case human judgments separately from immutable reports. Full finding decisions assign at most one finding per expected issue; uncertain and pending cases block aggregate quality metrics. Require every completed non-ambiguous case, including empty findings, to be explicitly judged. Revision-checked replacement/clearing prevents lost updates; clearing retains a tombstone revision. Evaluation deletion cascades these records. Source inspection is an explicit read from the exact pinned installed bundle, not stored source or an arbitrary file read.

## Consequences

Dashboard and CLI can repeat bounded configurations without selecting/downloading a model implicitly. A subset is clearly labelled and cannot stand in for the whole corpus. Human metrics require review effort and remain draft-label decisions, not independent ground truth. Reports and judgments are exportable together, but the original model results are not rewritten by judgments. Schema-8 upgrade preserves existing keys and creates a private backup. Comparisons, label audits and provenance evaluation remain later work.
