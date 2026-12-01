# 0012: isolate Codex capture validation from production provenance

Status: accepted for 7B.2 preparation, 1 December 2026. Live activation/validation pending explicit owner approval.

## Context

7B.1 established a documented candidate mechanism and safe example parser. It did not establish runtime behavior. Enabling arbitrary repository capture before real callback tests would turn claimed metadata into recorded authorship prematurely. The specification also requires a concrete recording/configuration proposal and opt-in before activation.

## Decision

Add a standalone experimental CLI with no backend connection. Prepare a new private temporary lab outside existing Git workspaces, watching one synthetic Python file. Generate an inactive project-local pre/post hook proposal using a quoted absolute interpreter command and five-second timeout. Do not install active configuration, alter global settings, bypass normal trust or start an agent/model.

Collect only bounded supplied metadata and one-file hashes, with hashed identifiers and independent optional model identity. Use private transactional SQLite with a 100-observation cap. Discard raw input, command/output, transcript fields and source bytes. Missing/reordered/duplicate/overlapping callbacks and inconsistent metadata remain incomplete/ambiguous. Report unknown attribution and unsupported/unverified capture even when fingerprints differ.

Keep the HTTP API, clients, backend schema 7, fixture-only insertion guard and immutable findings unchanged. Require a separately approved actual configuration and ordinary Codex hook review/trust for any real-session experiment. Cleanup removes only the reviewed owned hook file and empty directory, preserving unrelated configuration.

## Consequences

The preparation is runnable with synthetic input, so failure/privacy/storage boundaries can be reviewed before activation. It is not a general source scanner, attested recorder, production adapter or line mapper. Boundary hashes can reflect concurrent/manual/asynchronous edits and edit/undo. Missing model identity stays unknown. Codex's own session/account/retention behavior is separate from the collector and local review runtime. Sufficient real evidence may still be unavailable; retain the documented fixture fallback instead of inventing support.

See the [lab guide](../stage-7b-2.md), [investigation](../codex-capability-investigation.md) and [API/CLI reference](../api.md).
