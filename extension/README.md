# CodeTrace for VS Code

A native client for the CodeTrace **1.0.0 local MVP**. Inspect saved Python changes, open shared review findings and fingerprint-checked evidence, compare retained reviews, search indexed code and manage explicit source labels. The backend/dashboard are installed separately.

## Connect

1. Start the CodeTrace backend and explicitly register the trusted workspace's canonical Git root in the dashboard or CLI.
2. Install this VSIX in VS Code 1.95+ and open that root in a trusted local workspace.
3. Configure **CodeTrace: Service URL** (default `http://127.0.0.1:8765`) and **CodeTrace: Token File** (absolute private `access.token` path printed by the service). Empty Token File uses the standard CodeTrace state directory.
4. Run **CodeTrace: Open Local Review**. Use **Reconnect to Backend** after a restart/settings change.

The token belongs only in its private file, never settings, logs or URLs. Remote and virtual workspaces are unsupported. Each client shares backend repository/job/finding IDs; the editor follows its selected workspace without changing the dashboard's active selection. Closing the editor leaves the service running.

## Main commands

| Task | Commands |
| --- | --- |
| Changes | Refresh Changes; inspect staged/unstaged or explicitly selected untracked files. |
| Review | Start Deterministic Review; Start Local Model Review; Open Review by ID; Open Finding Evidence. |
| History | Filter Review History; Next/Previous Review History Page; Rate Finding; Cancel Review; Retry Review with Current Saved Inputs. |
| Comparison | Compare Saved Reviews; Filter Findings; Open Comparison Finding Evidence; Refresh/Clear Review Comparison. |
| Index | Search Indexed Code after an explicit dashboard/CLI index build. |
| Source labels | Show Source Labels; Label Saved Change; Remove Source Label; Inspect Provenance Adapter Support. |
| Data | Delete Selected Review; Clear Finished Review History; Configure Global Review Retention. |

Use the dashboard/CLI for evaluation controls and index management. Trees, Quick Picks and read-only documents follow editor themes and keyboard conventions. Multi-root windows ask which registered root to inspect.

## Evidence and limits

PY001 is one narrow deterministic rule. Optional model review requires an explicitly selected separately installed local model/runtime and supports diff, AST or related-code context. No model is downloaded and suggestions can be wrong.

Source access verifies the original scope fingerprint and selected paths; changed inputs are refused. Unsaved buffers are excluded. Historical findings and already opened documents are independent of current source and deletion. View filters preserve full comparison totals; added/resolved groups are candidates, not verified fixes. Feedback is not evaluation ground truth.

Human/AI labels are snapshot-bound self-reports. Missing or contradictory evidence stays unknown. Agent/model identity is not inferred, and automatic agent capture is unsupported pending separate validation.

The extension packages no Python engine, model, token or installer. Backend metadata/findings persist privately; raw source/diffs/prompts do not, although model finding text can quote source. Deletion/retention does not erase independent backups or open editor documents.

See the [project setup](https://github.com/hemantsoni23/CodeTrace-AI/blob/main/docs/setup.md), [demo](https://github.com/hemantsoni23/CodeTrace-AI/blob/main/docs/demo.md), [API](https://github.com/hemantsoni23/CodeTrace-AI/blob/main/docs/api.md), and [privacy guide](https://github.com/hemantsoni23/CodeTrace-AI/blob/main/docs/privacy.md). Licensed under MIT; the full LICENSE is included.
