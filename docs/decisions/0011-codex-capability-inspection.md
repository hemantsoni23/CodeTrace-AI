# 0011: assess Codex before enabling provenance capture

Status: accepted for checkpoint 7B.1, 1 December 2026.

## Context

7A has truthful user labels and fixture mappings. Current agent integrations change independently of CodeTrace, and a local schema or claimed tool output cannot prove that a file transition was captured from the user's running coding session. Hooks/configuration also require explicit opt-in before changes.

## Decision

Split 7B into a runnable investigation/inspection checkpoint and a later approved live-capture validation checkpoint. Record the reviewed documentation, local CLI version and selected schema checksums. Expose a dated built-in capability assessment with support/enabled false and runtime detection not performed.

Add an authenticated, registered-root inspector for deliberately supplied examples. Validate a narrow metadata subset, require exact canonical cwd, bound patch-command/header inspection, hash session/invocation identifiers and preserve a supplied model name independently. Do not execute commands, inspect arbitrary agent files, open candidate source or persist raw input. Treat patch headers as hints and tool response presence as presence only. All examples remain unverified with unknown source attribution. Reject unsafe hints and omit unsupported tools rather than parsing shell text.

Expose the assessment in both clients; provide example inspection in the dashboard/CLI. Retain schema 7, immutable findings and the fixture-only event-store guard. No active adapter, enable endpoint, ingestion route or agent configuration is added.

## Consequences

The checkpoint is testable without Codex, Ollama or a model session. A dated assessment may need updating when upstream behavior changes; it is not runtime discovery. API, UI and CLI clearly distinguish examples from captured evidence. Hashes permit correlation but do not encrypt or attest identifiers. Inputs remain transient and browser/editor internals can retain data independently.

7B.2 must prepare a concrete reviewable collector/configuration, obtain explicit opt-in, test real supported paths and provide scoped cleanup before enabling capture. If evidence remains insufficient, CodeTrace keeps the fixture-backed fallback. See the [investigation](../codex-capability-investigation.md) and [7B.1 guide](../stage-7b-1.md).
