# 0010: snapshot-bound self-reports and fixture provenance contracts

Status: accepted for checkpoint 7A, 1 December 2026.

## Context

CodeTrace can review exact saved changes, but cannot infer who wrote arbitrary code. Provenance needs a usable unknown default, explicit human/AI self-reports and testable event boundaries before promising support for an agent's changing integration surface. The model performing review must remain independent of code-source identity.

## Decision

Store labels separately from immutable findings and usefulness feedback. Bind them to registered repository/scope/snapshot/file hashes, path, selected untracked paths and optional changed after-side range. Recollect before creation; reject stale/skipped/deletion-only/unchanged-range targets. An identical normalized target/kind deduplicates. Preserve opposing reports and expose conflict instead of overwriting history. Resolve only added after-side lines, with bounded segments and explicit partial/mixed/unknown results. No author percentages or inferred model names.

Use additive schema-7 tables, metadata-only APIs and both-client evidence views. Paginate historical labels independently of live source; confirm removal. Cap labels/events at 500 each per repository. Review retention/index clearing remain separate; registration removal cascades provenance and backups remain independent. Raw source, transcripts, session IDs and free-text notes are not stored as provenance payloads.

Define a neutral typed event/adapter protocol and a clearly unsupported FixtureAdapter. Validate optional identities/hashes/ranges independently. Bounded transient fixture mapping requires exact pre/post file transitions and operation/ranges for an exact hunk. Missing data, staged targets, unsupported renames, subsequent changes/moves/undo or disagreement remain unmapped/ambiguous. Only synthetic fixture evidence can enter the internal store in 7A; no public ingestion/real adapter/hook is enabled. Fixtures never produce recorded_ai/mixed_recorded attribution.

## Consequences

Developers can label and inspect exact saved changes without an agent/model installation. Labels express self-report rather than proof. A change elsewhere in the scope can invalidate a label's fingerprint. Restoring identical content can reveal historical labels again, so hash matching is content binding and cannot establish edit lineage or surviving character authorship. Different untracked selections have different scope identities. Old review results remain stable and source labels are inspected through a fresh sidecar request; stale source refuses matching while historical label metadata remains available.

Stage 7B must investigate current official agent events and propose explicit configuration before enabling capture. Reliable evidence may be unavailable. Commit history, Git notes, transcript scanning, remapping across arbitrary edits and contribution percentages remain outside this checkpoint. See the [API](../api.md) and [7A walkthrough](../stage-7a.md).
