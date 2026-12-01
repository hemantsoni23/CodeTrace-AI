# Checkpoint 6B: search and explainable review context

**Stage 6 is complete.** Backend **0.9.0/API 1/schema 6**, dashboard/extension **0.6.0** add ranked filename/symbol/identifier search, checked source excerpts and optional diff/AST/related context for local-model reviews. Context preview runs without a model. PY001 remains independent of indexing and model setup.

## Upgrade and run

Stop the old CodeTrace service before upgrading. Keep its private data directory to preserve history. Schema 6 creates a private pre-upgrade backup, adds identifier metadata/context options, and preserves existing review tables, results, ratings and keys. Refresh older indexes after upgrade to populate identifier terms. See [database recovery](database.md).

From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
python3 scripts/create-demo.py /tmp/codetrace-stage6b-demo
python3 - <<'PY'
from pathlib import Path
root = Path('/tmp/codetrace-stage6b-demo')
(root / 'helpers.py').write_text('def work(value=1):\n    return value * 2\n')
(root / 'orders.py').write_text('from helpers import work\n\ndef load():\n    try:\n        return work()\n    except:\n        pass\n')
PY
git -C /tmp/codetrace-stage6b-demo add -- helpers.py
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage6b
```

Choose a new demo path; creation refuses an existing directory. The `git add` command stages only the synthetic helper in that demo, with no commit. CodeTrace does not stage source. The changed `orders.py` and unchanged tracked `helpers.py` make a reproducible related-context case. The separately untracked `new helper.py` stays excluded unless selected explicitly.

Open the printed address, normally `http://127.0.0.1:8765/`, connect with that service's private token and explicitly register `/tmp/codetrace-stage6b-demo`. These steps need no Ollama. Use another port if an existing service owns 8765, and use the same data directory in subsequent commands.

## Test search and preview without a model

1. In **Index**, select **Refresh Python index**. Expect **2 stored files · 2 parsed · 0 reused · 2 symbols**. A second unchanged refresh should reuse both files.
2. Search `work` with kind **Definitions** (`symbol`). Open checked source for `helpers.py`: expect its two numbered saved lines and `matched_at_read`. Filename `helpers.py` and identifier search `work` exercise the other modes. Scores/reasons are heuristics; results are historical metadata.
3. Edit/save `helpers.py` without refreshing. Opening its old result must refuse changed source and clear the previous excerpt. Restore its exact text or refresh/research before opening again.
4. Open **Reviews**, choose **Unstaged**, then preview **Diff only**. Select **Diff and enclosing Python structure** and preview again. Definitions/imports come from the selected snapshot; no index is needed for this mode.
5. Choose **Diff, Python structure and related candidates** and preview. Expect requested/effective `related`, one candidate `helpers.py`, its hash/reasons and bounded source. Expand **Supplied source excerpts** to inspect the actual numbered content. The initial diff baseline is not repeated as a selection item.
6. Leave the provider deterministic and start a review: PY001 still reports the handler at `orders.py:6–7`. Context choices apply to model reviews; preview itself creates no job. Untracked automatic candidates remain excluded.

A preview is transient. A later submission collects inputs again. Missing/stale index candidates or insufficient budget fall back visibly to AST/diff; a parse failure is also disclosed. Related source is saved worktree content even for a staged review, while enclosing AST uses the staged snapshot. Current source checks are historical observations, not continuous freshness.

```mermaid
flowchart LR
    Index["Refresh saved Python index"] --> Search["Search names and identifiers"]
    Search --> Open["Open only after generation and hash check"]
    Snapshot["Selected staged / unstaged / untracked snapshot"] --> Diff["Diff baseline"]
    Diff --> AST["Optional enclosing definitions / imports"]
    AST --> Related["Optional checked tracked candidates"]
    Index --> Related
    Related --> Preview["Offline bounded preview and reasons"]
    Related --> Model["Explicit local-model submission"]
    Model --> Validate["Findings require supplied changed-line evidence"]
    Validate --> History["Retain findings and context references"]
```

## CLI equivalents

If already registered in the dashboard, use that UUID. Otherwise register once:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage6b-demo --trust --name ContextDemo --data-dir /tmp/codetrace-stage6b
repo_id='<returned repository UUID>'
backend/.venv/bin/codetrace-server index start "$repo_id" --data-dir /tmp/codetrace-stage6b
index_job_id='<returned index job UUID>'
backend/.venv/bin/codetrace-server index wait "$index_job_id" --data-dir /tmp/codetrace-stage6b
backend/.venv/bin/codetrace-server index search "$repo_id" work --kind symbol --data-dir /tmp/codetrace-stage6b
backend/.venv/bin/codetrace-server index context "$repo_id" --scope unstaged --mode diff_only --data-dir /tmp/codetrace-stage6b
backend/.venv/bin/codetrace-server index context "$repo_id" --scope unstaged --mode diff_ast --data-dir /tmp/codetrace-stage6b
backend/.venv/bin/codetrace-server index context "$repo_id" --scope unstaged --mode related --max-related-files 3 --max-bytes 8192 --data-dir /tmp/codetrace-stage6b
```

Use the generation/hash returned by search; the hash is not a credential:

```sh
generation_id='<search generation UUID>'
content_hash='<helpers.py SHA-256 from search>'
backend/.venv/bin/codetrace-server index source "$repo_id" helpers.py --generation-id "$generation_id" --content-hash "$content_hash" --line-start 1 --line-end 2 --data-dir /tmp/codetrace-stage6b
```

`index context --path` repeats for explicit untracked scope. `--snapshot-hash` optionally pins the expected review snapshot. CLI source defaults to lines 1–80; lexical/filename hits have no line anchors, so select ranges explicitly when needed. The [API reference](api.md) documents all addresses, bodies, bounds, responses and errors.

## Optional model review and VS Code

Use your separately installed Ollama and an explicitly selected installed model. CodeTrace does not install/change/start/stop that runtime. Confirm its cloud features are disabled before local-only confirmation; loopback/model metadata is not runtime attestation. Follow the [5B setup](stage-5b.md) and keep the [initial model sample's limitations](model-verification.md) in mind.

In the dashboard, keep the previewed context mode, select **Local model**, confirm local-only configuration, list/select the exact installed tag, check readiness and submit. Results show requested/effective mode, reasons/hashes/omissions, bytes, model metadata and separate diff/related completion checks. **Inspect checked related source** revalidates its current generation/hash. Refreshing the index can make old context links stale while retaining historical results. Related-only paths cannot be finding locations; model advice can still be wrong.

CLI model example, only after local-only setup:

```sh
backend/.venv/bin/codetrace-server reviews start "$repo_id" --scope unstaged --provider local_model --model qwen2.5-coder:7b --confirm-local-only --context-mode related --max-related-files 3 --model-context-bytes 8192 --data-dir /tmp/codetrace-stage6b
```

For VS Code, compile/package and install `extension/codetrace-local-review-0.6.0.vsix`, then open this exact registered demo root and configure the service URL/absolute token-file path. Run **CodeTrace: Search Indexed Code** for a native search picker and bounded read-only checked excerpt. It offers the first 20 ranked hits. Index refresh remains in the dashboard/CLI. **Start Local Model Review** now prompts for Diff only / Diff + AST / Related code after model selection, then saved scope. **Open Review by ID** shows the same persisted context metadata and findings from the browser/CLI. Offline source preview is in the dashboard/CLI.

## Bounds and retained data

| Area | Bound / behavior |
| --- | --- |
| Search | Query 1–200 characters; up to 8 identifier terms; page 1–50 hits; stable score/path/kind ordering within a generation. |
| Source opening | Current indexed membership/generation/hash; 2 MiB UTF-8 file; at most 200 numbered lines / 32 KiB raw excerpt text. |
| Model input | Default 8192 bytes, configurable 1024–16384 across diff, AST and related JSON. Expanded modes initially reserve 60% for diff. |
| AST expansion | Up to 2 enclosing definitions and 2 imports per supplied file, 200 lines/range; total 40 selection references including related candidates. |
| Related selection | Default 3, maximum 5 tracked files; up to 8 query names, 50 hits/query, 10 source probes, 8 MiB total read charge, 120 lines/excerpt. |
| Context deadline | Separate cooperative 15 seconds after normal bounded snapshot collection. |
| Index identifier metadata | Up to 256 terms/file, 64 characters/term, capped frequency; literals/comments/docstrings excluded. |

Raw preview/source/context/prompt payloads are not stored in SQLite or browser storage. Context options/references/reasons/omissions are retained with review metadata. Validated model finding text may quote source. Index clear and review retention remain separate; backups/open editor documents can retain historical data. See [privacy](privacy.md) and the [design decision](decisions/0009-search-review-context.md).

## Verification and handoff

```sh
backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix dashboard test
npm --prefix dashboard run api:check
npm --prefix dashboard run build
npm --prefix dashboard run test:e2e
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix extension run package
npm --prefix extension run test:vertical
```

Suites own disposable repositories/services and do not commit changes. The vertical test uses a synthetic model by default; it is a transport/context/evidence check, not model-quality evaluation. For an installed-package test, set `CODETRACE_VSIX` and `CODETRACE_VSCODE_EXECUTABLE` to absolute package/editor paths. See [status](status.md) for actual results.

Stop for owner testing/push. Next is **7A: explicit evidence labels and provenance contracts**, with unknown attribution retained unless evidence supports it. Agent hooks require later explicit opt-in. Suggested commit: `feat: add indexed search and explainable review context`.
