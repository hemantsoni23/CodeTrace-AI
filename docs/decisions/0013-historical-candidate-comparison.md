# 0013: compare retained candidates with a separate exact key

Status: accepted for checkpoint 7C.1, 1 December 2026.

## Context

Saved finding fingerprints intentionally bind a snapshot. Reusing them across snapshots would turn an unchanged candidate into a removal/addition whenever unrelated source changes. Comparing model prose semantically or mapping shifted code without evidence would also overstate identity. A failed or cancelled review cannot safely stand for zero findings.

## Decision

Add a read-only authenticated comparison API and CLI for two distinct completed runs from one repository registration. Read both jobs and bounded findings in one SQLite transaction, preserving a coherent view during retention/deletion. Return both original jobs, group references, original finding totals and explicit saved input/reviewer/context differences. Do not read current source/Git/labels, invoke a model or persist comparison state. Keep schema 7.

Use exact_location_title_v1: rule/version/path/side/line start/end/category/severity and casefolded whitespace-collapsed title. Exclude snapshot hashes, finding IDs/fingerprints, explanatory text, model identity, feedback and source labels from matching. One candidate per side persists; one-sided keys are added/resolved candidates; duplicate keys on either side remain ambiguous without arbitrary pairing. No line movement, rename or fuzzy/semantic matching is attempted.

Require at most 100 retained findings per run and the existing 4 MiB response limit. Reject incompatible, oversized, missing and unsuccessful runs without partial counts. Disclose scope/hash/policy/provider/context differences and preserve original coverage/skips/freshness. Existing original-job evidence checks still apply before opening current source.

## Consequences

“Resolved” means absent from the candidate result, not a proven fix. Rewording or moving an issue may produce a removal/addition; identical coordinates/titles across different source can produce an imperfect match. Counts are candidate groups and original finding totals, not precision/recall, quality or authorship percentages. Model finding text can quote source and already-exported JSON is independent of later history deletion.

The checkpoint is runnable without an agent/model and adds no capture configuration. Live Codex validation remains separately pending approval. Dashboard/native comparison controls and finding filters follow in 7C.2. See the [walkthrough](../stage-7c-1.md) and [API](../api.md).
