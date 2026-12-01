# Checkpoint 7B.1: Codex capability assessment and example inspection

Backend **0.11.0/API 1/schema 7**, dashboard/extension **0.8.0** add a dated Codex capability report and metadata-only hook-example inspector. **Capture is unsupported, unvalidated and disabled.** This completes the investigation/inspection substage; real capture validation/configuration remains **7B.2** and requires explicit opt-in.

## Upgrade and run

Stop the previous CodeTrace service, keep its private data directory if you want existing history, rerun setup and restart. Upgrading from backend 0.10.0 keeps schema 7; there is no new migration or capture setting. Older schemas retain the existing private-backup migration rules.

From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
python3 scripts/create-demo.py /tmp/codetrace-stage7b1-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage7b1
```

Choose a new demo path. The helper creates synthetic staged baselines without a commit. Open the printed address, connect with its private token and register `/tmp/codetrace-stage7b1-demo` explicitly. No Codex/Ollama/model installation or account is needed for the product demo. No hook/configuration is installed.

## Dashboard walkthrough

1. Open **Provenance → Provenance adapter support**. Expect `capture_not_validated`, enabled false and a dated CLI schema review. The backend has not detected your runtime. Expand observation-path limitations to see scope.
2. Open **Inspect a Codex hook example**, then **Load synthetic hook example**. It fills the current registered canonical root and clearly synthetic identifiers. Model defaults to null.
3. Select **Inspect hook example**. Expect recognized_format, source unknown and capture verified false. `sample.py` is only an unverified header hint; the file need not exist or match that patch. Raw input is cleared after success. Only supplied model metadata, hints, presence flags and correlation hashes are returned.
4. Load another example, change `tool_name` to `Bash` and inspect. Expect unsupported_tool and no inferred file list. The command is not executed.
5. Try malformed JSON or the wrong cwd. Local invalid JSON is refused without echoing it; a different canonical root is rejected by the API. Input changes cancel obsolete responses.
6. Existing source labels remain separate. Inspection creates no event, label, review, index job or capture setting. A successful-looking tool response still does not prove source authorship.

```mermaid
flowchart TD
    Assessment["Dated docs and local schema investigation"] --> Report["Unsupported and disabled capture assessment"]
    Example["Explicit synthetic hook JSON"] --> Root["Authenticated registered-root check"]
    Root --> Inspect["Bounded metadata and header hints"]
    Inspect --> Output["Unknown attribution and unverified hints"]
    Report --> Clients["Dashboard / CLI / native document"]
    Inspect --> Discard["Discard raw example, no persistence"]
    Plan["Future concrete capture/configuration proposal"] -. owner opt-in .-> Verify["7B.2 real event and snapshot validation"]
```

The inspector is not a Codex capture hook. Do not wire its ordinary JSON response into an active hook configuration; it has no hook decision/collector protocol.

## CLI walkthrough

If already registered in the dashboard, use that UUID; otherwise register once:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage7b1-demo --trust --name AdapterDemo --data-dir /tmp/codetrace-stage7b1
repo_id='<returned repository UUID>'
backend/.venv/bin/codetrace-server provenance adapters --data-dir /tmp/codetrace-stage7b1
```

Create an explicit synthetic example outside Git. Resolving the demo path matters on macOS, where `/tmp` is an alias for `/private/tmp`:

```sh
python3 - <<'PY'
import json
from pathlib import Path
example = {
    'hook_event_name': 'PostToolUse',
    'session_id': 'synthetic-session',
    'turn_id': 'synthetic-turn',
    'tool_use_id': 'synthetic-tool',
    'cwd': str(Path('/tmp/codetrace-stage7b1-demo').resolve()),
    'tool_name': 'apply_patch',
    'model': None,
    'tool_input': {'command': '*** Begin Patch\n*** Update File: orders.py\n@@\n-old\n+new\n*** End Patch'},
    'tool_response': {'example': True},
}
Path('/tmp/codetrace-hook-example.json').write_text(json.dumps(example))
PY
backend/.venv/bin/codetrace-server provenance codex-inspect "$repo_id" --event-file /tmp/codetrace-hook-example.json --data-dir /tmp/codetrace-stage7b1
```

Expect `recognized_format`, source `unknown`, capture false, supplied model null and an unverified update hint for orders.py. The example does not need to match the file because no candidate source is read. For stdin, use `--event-file -` and redirect the explicit JSON file. The CLI reads at most 16 KiB and never discovers transcripts/configuration automatically. Oversized/invalid input fails without echoing raw content. Do not put a real token into an example or URL; the CLI uses its existing private token file.

## VS Code

Run `sh scripts/setup-dev.sh`, package with `npm --prefix extension run package` and install `extension/codetrace-local-review-0.8.0.vsix`. Open the exact registered root and configure the service URL/absolute token-file path. **CodeTrace: Inspect Provenance Adapter Support** opens the same read-only assessment with tool-path limits and reviewed version. It does not launch Codex. Existing source-label and review commands remain available. Example JSON inspection is in the dashboard/CLI.

## What the investigation establishes

The [capability report](codex-capability-investigation.md) links current official sources and records local CLI **0.171.0-alpha.13.2** schema evidence. Hooks are a candidate mechanism; real pre/post transitions and coverage have not been captured or validated. Generated schemas and supplied JSON do not establish verified event origin or authorship. Shell/editor/paste paths remain unknown until tested independently. Missing model identity stays unknown and is not derived from agent or review-model names.

Bounds: usual 64 KiB API body; at most 16 KiB command inspection; UI/CLI examples at most 16 KiB; 20 distinct path/action hints; exact canonical registered-root cwd; no candidate filesystem reads. Payload validation is deliberately narrower than full upstream schema validation. See [API](api.md) for request/response/error details and [privacy](privacy.md) for retention boundaries.

## Verification and handoff

```sh
backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix dashboard test
npm --prefix dashboard run api:check
npm --prefix dashboard run build
CI=true DEBUG=pw:webserver npm --prefix dashboard run test:e2e
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix extension run package
npm --prefix extension run test:vertical
```

Tests own disposable services/repositories and synthetic examples, with no real model/agent turn or hook installation. They verify privacy/no persistence/no execution, workspace/auth/CSRF/bounds, missing model, correlation hashes, unsupported tools, stale UI responses, escaped metadata and both-client assessment views. [Status](status.md) records actual results.

Stop for owner testing/push. **7B.2 next:** prepare and review a concrete isolated collector/configuration, obtain explicit opt-in, then verify harmless real pre/post events before enabling any supported capture. There is nothing to uninstall from hooks in 7B.1. Suggested commit: `feat: add Codex capability assessment and safe hook inspection`.
