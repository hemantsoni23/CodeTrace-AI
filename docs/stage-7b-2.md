# Stage 7B.2: isolated Codex validation lab

**Preparation is implemented; real hook activation and live validation are pending owner approval.** Backend package **0.12.0/API 1/schema 7** adds the standalone `codetrace-codex-lab` CLI. Dashboard/extension remain **0.8.0**, with 45 HTTP operations/36 paths. No supported production adapter or recorded attribution is added.

The [investigation](codex-capability-investigation.md) reviewed Codex CLI **0.171.0-alpha.13.2**. The current official [hooks guide](https://learn.chatgpt.com/docs/hooks) describes project-local .codex/hooks.json, exact-definition review/trust and pre/post events. Documentation and generated schemas are not evidence of a live callback. Do not bypass hook trust or modify existing user/system/project hooks to run this experiment.

## Prepare without enabling hooks

From the project root:

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-codex-lab prepare /tmp/codetrace-codex-lab-demo
backend/.venv/bin/codetrace-codex-lab report --lab /tmp/codetrace-codex-lab-demo
```

Choose a new path. The CLI accepts an OS temporary directory outside existing Git workspaces and refuses existing targets. It creates a private 0700 lab/workspace, synthetic sample.py containing `value = 1`, a 0600 manifest/database and inactive proposed-hooks.json. It **does not create .codex/hooks.json**, contact the backend/Codex/Ollama or start a model. Canonical paths are returned because macOS /tmp aliases /private/tmp. Expect zero observations, no pairs, capture_supported/capture_verified false and source_attribution unknown.

To exercise the collector with an explicitly synthetic pre/post pair, create a small JSON input outside Git:

```sh
python3 - <<'PY'
import json
from pathlib import Path
root = Path('/tmp/codetrace-codex-lab-demo').resolve()
event = dict(
    hook_event_name='PreToolUse', cwd=str(root / 'workspace'),
    session_id='synthetic-session', turn_id='synthetic-turn',
    tool_use_id='synthetic-call', tool_name='apply_patch', model=None,
    tool_input={'command': 'synthetic command; never executed'},
)
Path('/tmp/codetrace-lab-pre.json').write_text(json.dumps(event))
event.update(hook_event_name='PostToolUse', tool_response={'synthetic': True})
Path('/tmp/codetrace-lab-post.json').write_text(json.dumps(event))
PY
backend/.venv/bin/codetrace-codex-lab collect --lab /tmp/codetrace-codex-lab-demo < /tmp/codetrace-lab-pre.json
backend/.venv/bin/codetrace-codex-lab collect --lab /tmp/codetrace-codex-lab-demo < /tmp/codetrace-lab-post.json
backend/.venv/bin/codetrace-codex-lab report --lab /tmp/codetrace-codex-lab-demo
```

Collection is deliberately quiet. Expect one fingerprint_unchanged pair, null supplied model and unknown attribution. It describes supplied test input, not an observed real agent event. Use a **fresh lab** for a later real-session experiment so fixture observations are not mixed with it.

## Recording method

| Item | Bound or meaning |
| --- | --- |
| Watch target | Only the lab's synthetic workspace/sample.py. Input paths/commands never select source files. |
| Hook metadata | Exact canonical cwd; PreToolUse/PostToolUse; session/turn/tool-call IDs; canonical apply_patch, Bash or mcp__ name; optional independent model. |
| Input/file bounds | 64 KiB JSON input; at most 64 KiB + 1 byte/file snapshot; 100 retained observations. |
| File checks | Bound workspace inode/device; no-follow/nonblocking open; regular single-link UTF-8 file; before/after identity checks. Missing/unsafe/oversized/changed reads are disclosed. |
| Persisted state | Private local SQLite: hashes, phase, tool, supplied model, timestamp, file state/hash, response-presence flag and fixed diagnostics. Manifest retains the canonical lab path and workspace identity. |
| Discarded data | Raw hook JSON, commands/outputs, source bytes, prompts, transcript paths and unhashed IDs. No source diff/ranges are retained. |
| Pairing | Missing phases incomplete; duplicate/reordered phases, overlaps or tool/model disagreement ambiguous. Changed/unchanged fingerprints are observations, not a tool-success/authorship verdict. |
| Failure behavior | Handled collector errors emit no stdout/stderr and return 0. This supplies no permission decision, model context or blocking response. The proposed outer hook timeout is five seconds; SQLite lock timeout one second. |

The report also samples the current watched file. Matching a historical hash cannot exclude an intervening edit/undo. Manual or asynchronous writes during an interval can affect it. Same-user processes can submit fabricated input; this is not process attestation. Missing model metadata remains unknown. The tool never promotes its report to a production adapter or imports it into review/provenance tables.

```mermaid
sequenceDiagram
    participant Owner
    participant Codex
    participant Collector
    participant Lab
    Owner->>Lab: Prepare private synthetic workspace and inactive proposal
    Note over Owner,Codex: Explicit activation approval and ordinary hook trust required
    Codex->>Collector: PreToolUse JSON
    Collector->>Lab: Retain metadata and one-file hash
    Collector-->>Codex: Exit 0, no output/decision
    Note over Codex: Tool may change source, unobserved edits can also occur
    Codex->>Collector: PostToolUse JSON
    Collector->>Lab: Retain metadata and one-file hash
    Collector-->>Codex: Exit 0, no output/decision
    Owner->>Lab: Explicit report
    Lab-->>Owner: Historical pairs, omissions and unknown attribution
```

## Proposed activation, not performed

The generated proposed-hooks.json contains this shape. Its actual command uses the absolute current virtualenv Python path and shell-quotes every argument, including paths with spaces/quotes:

```json
{
  "description": "CodeTrace disposable one-file validation lab; not a production adapter",
  "hooks": {
    "PreToolUse": [{
      "matcher": "^(apply_patch|Bash|mcp__.*)$",
      "hooks": [{"type": "command", "command": "/absolute/backend/.venv/bin/python -m codetrace_backend.provenance.codex_lab collect --lab /private/tmp/codetrace-codex-lab-live", "timeout": 5}]
    }],
    "PostToolUse": [{
      "matcher": "^(apply_patch|Bash|mcp__.*)$",
      "hooks": [{"type": "command", "command": "/absolute/backend/.venv/bin/python -m codetrace_backend.provenance.codex_lab collect --lab /private/tmp/codetrace-codex-lab-live", "timeout": 5}]
    }]
  }
}
```

Before activation, review the **actual generated file**, its collector code and watch target. The concrete proposal is:

1. Obtain owner approval for this isolated recording method and a small synthetic Codex session.
2. Create only the fresh lab workspace's .codex directory and copy the exact reviewed proposal to .codex/hooks.json **exclusively**, refusing an existing destination. No user/system hooks, global settings or project repository hooks are replaced.
3. Start a fresh normal Codex CLI session with the lab workspace as cwd. Use `/hooks` to review/trust the exact definitions through ordinary controls. Existing user/system hooks may also load under Codex's normal configuration; no claim of a separate account/profile is made. Do not use trust/approval bypass flags. Codex can record its usual trust/session state.
4. Request tiny edits only to sample.py: apply_patch `value = 1` → `value = 2`; a shell write → `value = 3`; a harmless failing shell command without an edit. Review events/report after each. A real Codex model turn uses that client's existing account/runtime and can consume its quota; the CodeTrace local review model is separate.
5. Try an MCP/editor write only if that tool is already available and separately understood. Otherwise record the gap. No server/plugin/dependency is installed for coverage. Test manual edits/undo and document that hash equality is not edit lineage. Inspect concurrent/asynchronous paths separately before claiming support.

| Path | Validation status |
| --- | --- |
| Synthetic patch/shell/MCP metadata | Automated lab coverage; no live origin claim. |
| Real apply_patch / shell / failed shell | Pending activation approval and observation. |
| Direct editor/MCP tool | No live tool configured or validated by this substage. |
| Paste/inline/manual edits | Not captured as author/model identity. |
| Production mapping/ingestion | Disabled; unknown/fixture fallback retained. |

## Disable and cleanup

End the test session first. Disable the two lab definitions through Codex's normal hook UI if needed. Remove **only** the lab workspace's .codex/hooks.json after checking that its bytes match the reviewed proposed-hooks.json; if it changed, inspect it and preserve unrelated content. Remove .codex only if empty. Start a fresh session to confirm the project-local callbacks are gone. Do not modify ~/.codex, system hooks, other project hooks, Git hooks or unrelated trust records.

Once callbacks are removed and lab processes stopped, the owner can delete the disposable lab and any explicit synthetic input/report files. Keep any desired redacted verification summary separately. Lab SQLite is independent of backend retention/backups; deleting it is not forensic erasure. Codex's own session history is independently managed and may contain synthetic prompts/tool text.

## Verification and handoff

```sh
backend/.venv/bin/python -m unittest discover -s backend/tests -v
npm --prefix dashboard run api:check
backend/.venv/bin/codetrace-codex-lab --help
```

Tests use supplied synthetic inputs and subprocesses without installing active hooks or running an agent/model. They cover privacy, file/input/storage bounds, workspace/state safety, missing/duplicate/reordered/overlapping events, independent tool/model metadata, concurrent writers and quiet failure behavior. [Status](status.md) records actual results. Real validation remains pending; this is not a completed live adapter. Suggested preparation commit: `feat: prepare isolated Codex provenance validation lab`.
