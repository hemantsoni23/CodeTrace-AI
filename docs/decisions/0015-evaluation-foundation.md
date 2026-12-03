# 0015: establish dataset and scoring semantics before queued evaluations

Date: 3 December 2026. Status: accepted for checkpoint 8A.1.

Evaluation needs stable fixture identity, transparent labels and denominators that do not hide skipped cases. Queue/UI behavior should consume those shared definitions rather than inventing scores while running jobs. Split 8A into an offline foundation, persistent service lifecycle and dashboard/model controls.

Package a versioned authorised synthetic corpus with draft labels, rationale, issue anchors and fixed development/designated-held-out assignments. Bind reports to the complete dataset SHA-256, policy, provider/rule versions and environment. The public implementation-authored holdout is not independent blind validation. Initial labels explicitly need human review.

Use the production Git reader, PY001 rule and finding validator in disposable index/worktree fixtures without commits or code execution. The CLI dispatches before service discovery and requires no running service, registration, token or model. Per-case cleanup and bounded inputs/errors prevent fixture work from affecting existing workspaces.

For this deterministic checkpoint, score exact rule/version/path/range anchors. One expected issue earns one credit; duplicates and partial ranges do not inflate recall. Unsupported/skipped/unfinished known issues remain misses. Ambiguous cases remain unscored and visible. Zero denominators are null. Location validity, failure, completion and skips are separate from usefulness. Model semantics and provenance rates require later explicit judgment/measurement and are not inferred.

Return bounded JSON with optional exclusive private-file export, leaving schema 7 and the 46-operation API unchanged. Backend becomes 0.14.0; clients remain compatible at 0.9.0. No new dependency is needed. 8A.2 will add durable evaluation datasets/jobs/runs and authenticated API lifecycle using the same runner/scorer; 8A.3 adds dashboard/model evaluation. See the [protocol](../evaluation.md) and [walkthrough](../stage-8a-1.md).
