# Codex provenance capability investigation

Assessed **1 December 2026** for checkpoint **7B.1**. Result: a candidate integration, with **capture not validated, unsupported and disabled** in CodeTrace. This report is dated evidence, not detection of a user's installed runtime.

## Evidence reviewed

The local `codex --version` command reported **0.171.0-alpha.13.2**. Only version/help and offline protocol-schema generation were used. No model session, active hook, transcript or agent configuration was inspected or enabled. The CLI warned that PATH aliases could not be created under the filesystem restrictions; no escalation was used for those CLI commands.

The official [Hooks guide](https://learn.chatgpt.com/docs/hooks) documents pre/post local-tool observations, canonical tool names, independent model metadata and hook trust requirements. It also cautions that specialized paths can be omitted. The [upstream generated schema directory](https://github.com/openai/codex/tree/main/codex-rs/hooks/schema/generated) is linked by that guide, which warns that main-branch schemas may differ from releases. CodeTrace's example parser is a deliberately narrower inspection subset, not full upstream wire validation.

The official [app-server guide](https://learn.chatgpt.com/docs/app-server) describes version-specific schema export and file-change item lifecycles. Starting another app-server is not evidence that an observer has subscribed to this existing desktop chat. No connection to a user's running app-server was attempted.

Reproduce local schema generation without starting a model turn:

```sh
codex --version
codex app-server generate-json-schema --out /tmp/codetrace-codex-schemas
```

Generated output is specific to that CLI build. The assessment used these local artifacts; only checksums are documented, not generated bundles:

| Artifact | SHA-256 |
| --- | --- |
| v2/HookStartedNotification.json | 79f69e20fcad493d17118a2c1d700ce606ae97341fed46a3155d048d24eb4146 |
| v2/HookCompletedNotification.json | 7051ae75b558032ca6c13a4aae91ee0734ef8384890575af9821f87206989179 |
| v2/ItemCompletedNotification.json | 014920e27bd4b0d96bb63b1341251fd90b8f1708d865b3894fe3dfd6f0a83385 |

These prove which local schemas were reviewed, not that an edit event was emitted or that every tool path is covered. The selected app-server notifications are not captured command-hook payloads.

## CodeTrace support assessment

| Edit path | Current decision |
| --- | --- |
| Explicit apply_patch tool | Inspect supplied pre/post example metadata and canonical Python header hints. No verified file transition or recorded attribution. |
| Bash / exec_command writes | Do not interpret shell command strings as reliable edited-file evidence. No execution or file inference. |
| MCP/direct editor write tools | Payload-specific capture remains unvalidated; examples report unsupported tool. |
| Paste, inline completion, manual edits | No complete observation, model inference or authorship claim. |
| Existing chat/app-server history | No transcript scanning, daemon attachment or historical reconstruction. |
| Other agents/models | No agent detector. An explicitly supplied model name is independent metadata; a missing value remains unknown. |

These are implementation choices and conservative limits, not claims that Codex lacks every possible integration path. Hooks exist in the reviewed documentation, but CodeTrace has not yet validated an enabled live capture path.

## Why capture stays disabled

A JSON object can claim a successful tool or model identity. Parsing it does not prove its origin, completed filesystem effects or surviving source. A future collector needs a reviewed configuration, reliable pre/post file fingerprints, explicit workspace binding, correlation/cancellation handling and conservative range mapping. Concurrent edits, retries and mismatches must remain unknown. A post-tool output alone is insufficient evidence for those claims.

The inspector therefore returns only supplied metadata, header hints, hashed correlation identifiers and reasons. It does not read candidate files or write events, labels, jobs or capture settings. A recognized format never yields recorded_ai/mixed_recorded. Existing exact-snapshot user labels and fixture-only storage remain independent.

## Gate for 7B.2

Before enabling any capture:

1. Prepare the exact isolated test configuration and collector code for review, naming files/commands, retained metadata, scope and cleanup.
2. Obtain explicit owner opt-in before writing/enabling hooks or changing agent settings. Preserve unrelated configuration and normal hook trust/approval protections.
3. Inspect minimal harmless real events, compare emitted fields with the selected version and avoid prompts/transcripts/raw source retention.
4. Validate apply_patch, direct editor/MCP and shell write paths independently, including failures, asynchronous command completion, overlaps, manual edits, undo and stale snapshots.
5. Enable only the paths supported by observed evidence. Disclose remaining gaps, missing model identity and lack of process attestation. If reliable evidence is insufficient, retain the documented noncapturing fallback.
6. Supply disable/uninstall instructions that remove only owned configuration and preserve unrelated hooks.

No proposed hook is enabled by 7B.1 and no trust bypass is used. The [7B.1 walkthrough](stage-7b-1.md), [API](api.md) and [decision](decisions/0011-codex-capability-inspection.md) describe the runnable inspection checkpoint.

## 7B.2 preparation update

Rechecked the same official hooks guide and local CLI version **0.171.0-alpha.13.2** on 1 December 2026. The guide documents trusted-project .codex/hooks.json, normal exact-definition review/trust, synchronous pre/post callbacks and exit 0 with no output. These inform the proposed isolated lab configuration; they are not an observed runtime result.

The [7B.2 lab](stage-7b-2.md) is implemented with an inactive proposal, private bounded one-file hash/metadata collector, unknown attribution and no production import. Synthetic tests exercise concurrency, failure and privacy boundaries. The actual proposed file is reviewable before any activation. No active hook/configuration was written and no real agent turn or transcript was inspected. Live patch/shell/MCP behavior remains unvalidated, so the original unsupported/disabled product assessment still applies.
