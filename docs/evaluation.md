# Evaluation protocol

Checkpoint **8A.1** provides a deterministic offline evaluation foundation in backend **0.14.0**. It runs the production saved-change reader, PY001 analysis and evidence validation on a bundled synthetic corpus. 8A.2 adds persistent jobs/API using the same runner and scorer in backend 0.15.0. Dashboard evaluation, model/context comparisons and provenance evaluation follow later. This is a measured fixture baseline with draft labels, not an independent accuracy benchmark.

## Dataset and labelling

The MIT-licensed [python-review-v1 corpus](../backend/src/codetrace_backend/evaluation/fixtures/python-review-v1.json) contains **24 synthetic changes**, assigned permanently to **16 development** and **8 designated held-out** cases. There are **14 issue-labelled cases with 15 known issues**, **7 clean cases**, and **3 ambiguous cases**. Every case supplies before/after file content, a rationale, tags, a split and optional exact after-side issue anchors. Reader limits are explicit and retained per case.

Initial labels were drafted with AI assistance during implementation and have **not been independently reviewed by the project owner or another reviewer**. Clean means no issue under that fixture's stated contract, not universally safe code. The intentional probe-harness case is a contextual clean judgment and deliberately exposes a PY001 false positive. An ambiguous case has insufficient intent/semantic evidence to establish usefulness ground truth; it remains visible without automatic precision/recall credit.

The held-out split is public, authored during the same implementation and exercised by regression tests. It is a designated holdout for development discipline, not blinded or independent evidence. Tune on development cases, preserve split assignments, and disclose exposure. Any label/source/split/policy change should be reviewed and versioned; reports record the complete dataset SHA-256. A future independent reviewer should record the rationale for label changes rather than turning usefulness feedback into ground truth.

Coverage includes introduced and existing exception handlers, async code, multiple issues, removed validation, off-by-one boundaries, an unchecked external response, a related function contract outside the diff, instruction-like comments, filenames with spaces, missing trailing newlines, actual synthetic rename/deletion metadata, invalid syntax, binary content and a deliberately small reader budget. Fixtures never contact an external API or execute source.

## Exact matching policy

The scoring policy is **exact_rule_anchor_v1**, separate from saved-run candidate comparison. A prediction earns one true positive only when its validated after-side location and **rule ID, rule version, path, start and end** exactly match an unclaimed expected issue. IDs and explanatory prose are excluded from this rule-specific proxy. Each expected issue can be claimed once; deterministic finding-ID order resolves duplicate claims without changing aggregate counts.

| Situation | Treatment |
| --- | --- |
| One exact rule/anchor match | One true positive and one known issue found. |
| Duplicate beyond an already matched issue | False positive; no additional recall credit. |
| Overlapping but nonidentical range | Recorded as partial when applicable, false positive, and the unclaimed expected issue remains a false negative. |
| Different path/rule/version or invalid location | No match; false positive and the expected issue remains missed. |
| Known issue with no supported rule matcher | False negative when not found; a generic LLM001 at the same line does not establish semantic correctness. |
| Clean case with a warning | False positive against that draft fixture contract. |
| Ambiguous case | Findings/locations remain visible; findings are unscored, excluded from precision/recall and clean-case rates. |
| Skipped, failed, cancelled or not-run issue case | Expected issues remain false negatives; no denominator is silently discarded. |

Issue anchors must exist in the labelled after snapshot. Removing a guard can introduce an issue at a surviving line without adding that line; such cases may have no changed after-side evidence and remain visible misses. Prediction location validity is stricter: the path must be in the collected snapshot, not skipped, the after range must exist, and it must intersect added after-side lines. This follows the current review evidence contract and is not semantic issue validation.

This automated match is suitable for PY001's narrowly defined pattern. It is not a human judgment of arbitrary model suggestions. Future model evaluation needs explicit issue-level judgment and ambiguity handling before reporting general finding precision; matching prose or coordinates alone is insufficient.

## Metrics and execution states

| Field | Definition |
| --- | --- |
| `true_positives` / `false_positives` / `false_negatives` | Exact matches / unmatched scored findings / unmatched expected issues. |
| `known_issues` | TP + FN across every selected issue-labelled case, including unfinished cases. |
| `precision` | TP / (TP + FP), an exact rule/anchor proxy against draft labels. |
| `recall` | TP / known issues, with unsupported and skipped issues retained. |
| `false_positives_per_clean_change` | False positives on labelled-clean cases / selected clean cases. Inspect completion/skips; unfinished clean cases do not contribute observed findings. |
| `location_validity` | Findings with valid changed after-side locations / all returned findings, including unscored ambiguous findings. |
| `failure_rate` | Failed cases / attempted cases. Cancellation is reported separately; not-run cases are outside the attempted denominator. |
| `completion_rate` | Completed cases / all selected cases. Completion can include skipped/no-checks results. |
| `skipped_files` / `no_checks_cases` | Coverage omissions / completed cases where no check ran; distinct from execution failures. |
| `mean_duration_ms` / `p95_duration_ms` | Attempted-case elapsed time including fixture preparation, Git collection, analysis and cleanup; p95 uses the nearest-rank method. |
| `provenance` | `not_evaluated`; coverage/accuracy/unknown/ambiguity rates are null, not invented zeros. |

Dataset metadata describes the complete corpus; `metrics` and per-case outcomes describe only the selected split. Undefined denominators are JSON null. An execution status of `completed` does not mean all files were checked or all issues found. The evaluator is not a quality gate: a completed run exits 0 even with misses and false positives. Incomplete executions exit 2 with a report; input/setup/export failures exit 1. Inspect status, completion, failed/not-run cases and skips before interpreting any score.

The runner checks a cooperative total deadline (default 60 seconds, configurable 1–300) and cancellation at case/read/analysis boundaries. An in-flight Git subprocess keeps its existing 15-second bound; AST work has existing node limits. The timeout is not a hard process kill. Cancellation/deadline stop later cases, which remain explicitly not run and retain known-issue misses. Abrupt process termination or an interrupted final export may leave no complete report.

## Initial deterministic measurement

The following is the **all-case fixture run on 3 December 2026**, not a held-out performance claim:

| Observation | Result |
| --- | --- |
| Selected / completed / failed | 24 / 24 / 0 |
| Scored / ambiguous cases | 21 / 3 |
| Known issues / exact matches / misses | 15 / 8 / 7 |
| False positives / unscored warnings | 1 / 1 |
| Precision proxy / recall | 8/9 ≈ 88.9% / 8/15 ≈ 53.3% |
| False positives per clean change | 1/7 ≈ 0.143 |
| Valid returned locations | 10/10 |
| Skipped files / no-checks cases | 8 / 8 |

The gaps include unsupported validation/boundary/API/related-contract issues and a deliberately excluded source-budget case. The false positive is the draft intentional probe-harness case. One warning on an ambiguous recovery example is not scored. Location validity is expected from the production validator and does not establish that the warning is useful. The report records backend/engine/Python/Git/system/architecture and actual timing; inspect your own run for latency because hardware and fixture setup affect it.

The public draft corpus is small and partly aligned with PY001. Do not present these percentages as production accuracy, independent quality evidence or a comparison showing local-model improvements. No model is called in 8A.1.

## Reports, storage and reproduction

Use the [8A.1 walkthrough](stage-8a-1.md). Reports contain dataset identity/hash/label limitations, execution/configuration/environment, aggregate metrics and per-case findings/coverage/matches/misses. They omit raw source/diffs, prompts, absolute temporary paths and credentials. UUIDs, timestamps and timing vary; dataset identity/policy/configuration and resulting counts enable reproduction.

Reports are stdout JSON, optionally written to a newly created private 0600 file with a 4 MiB bound. Existing files and final symlinks are refused. Exports are independent files, outside service history retention/backups. Before/after fixture source is intentionally public package data. Temporary repositories use fresh indexes without commits, with global/system Git configuration, hooks and external filters excluded from preparation/collection. Existing project source/index/config is never used as an evaluation workspace.

8A.2 implements persistent evaluation datasets/jobs/runs through the shared service using this runner/scorer; see the [walkthrough](stage-8a-2.md). 8A.3 adds dashboard/model controls and appropriate judgment workflows; 8B covers comparisons and broader hardening. The existing saved-review comparison feature compares candidates and is not the dataset scorer.


## Persistent service runs

`evaluations run` remains offline. `evaluations start` submits to the running service, whose `evaluations` capability requires backend 0.15.0 or compatible support. Service jobs pin the dataset SHA-256/version, original source-free case/label manifest, options, backend version and matching policy before joining the shared FIFO. No registered repository or model is required. The same scorer and 24-case source corpus are used; report IDs equal the persistent evaluation job ID.

An execution result of completed maps to a completed job even with misses/false positives. A timeout or case failure maps to a failed job with an inspectable partial report; a cooperative cancellation can retain a cancelled report. All selected known issues remain in report denominators. Fatal/invalid/oversized output is failed without a report. A cancellation accepted just before a completed report commits wins and discards that completed report. Progress counts attempted cases, excluding not-run cases.

Only progress and the final report are persisted, not a checkpoint for resuming individual cases. Previously running jobs become interrupted on restart, with no result; a new explicit retry starts the selected split again. Queued jobs verify the installed dataset/evaluator before execution and fail visibly if the pinned inputs are unavailable or changed. Retry retains the original dataset hash and captures the current installed evaluator; choosing a changed dataset requires a new explicit submission.

`catalog` describes currently installed bundles, while each saved job returns its original dataset manifest. Report retrieval/metrics are historical and do not re-read source or run a model. Read responses and stored complete job/report payloads are bounded to 4 MiB. List pages omit full reports/case manifests. Reports live in the private service database and backups; review retention and repository deletion do not apply. Terminal evaluation deletion clears its key/report, nulls surviving retry-parent links, and collects an otherwise unreferenced manifest. Independent JSON exports/backups remain separate copies. See the [API reference](api.md).
