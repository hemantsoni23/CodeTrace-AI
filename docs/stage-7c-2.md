# Checkpoint 7C.2: comparison and finding filters in both clients

Dashboard/extension **0.9.0** add saved-run comparison controls and finding filters. Backend **0.13.0/API 1/schema 7** stays unchanged, with **46 operations/37 paths**. No model, new dependency, migration or enabled agent hook is needed. Stage 7C is implemented; the independent 7B.2 live-capture validation still awaits explicit configuration approval.

## Start a model-free demo

From the project root, prepare the clients and choose fresh disposable paths:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage7c2-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage7c2
```

Keep the service terminal open. If port 8765 is occupied, use `--port 8872` on `start`, then open/configure that printed address in both clients. CLI commands discover the port from the same data directory. Existing backend 0.13.0 installations need only the client rebuild/reload; stop older backends before upgrading, preserving their data directories.

In a second terminal, register the synthetic repository and retain the returned UUID. The demo creates staged baselines without a commit and does not change the project repository.

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage7c2-demo --trust --name CompareDemo --data-dir /tmp/codetrace-stage7c2
repo_id='<returned repository UUID>'
backend/.venv/bin/codetrace-server reviews start "$repo_id" --data-dir /tmp/codetrace-stage7c2
baseline_id='<returned job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$baseline_id" --timeout 30 --data-dir /tmp/codetrace-stage7c2
backend/.venv/bin/codetrace-server reviews start "$repo_id" --data-dir /tmp/codetrace-stage7c2
candidate_id='<second job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$candidate_id" --timeout 30 --data-dir /tmp/codetrace-stage7c2
```

Both runs should have one PY001 warning at `quantities.py:4–5`. Distinct finding UUIDs are expected. Keep the files unchanged for the initial evidence checks.

## Dashboard

1. Open the printed service address and connect using its private token file. Select **CompareDemo → Reviews**.
2. Enter `baseline_id` and `candidate_id` under **Compare saved reviews**, or open each run by ID and use **Use selected review as baseline/candidate**. Change a history scope/status filter or page: the two IDs stay pinned independently.
3. Select **Compare reviews**. Expect **0 added / 0 resolved / 1 persisting / 0 ambiguous**, with **1 baseline / 1 candidate findings**. Original scopes, hashes, configuration/coverage and matching limits are inspectable. Comparing creates no job.
4. Under **Comparison finding filters**, choose **info**. Expect zero visible groups while the complete totals above remain unchanged. Clear filters; try `quantities` in the path filter and **persisting** for group status. A matching member keeps the whole group visible. Single-review finding filters above work independently.
5. Select **Check candidate evidence**. It should show the original after-side changed lines. Expand matching limits and configuration details with the keyboard. The layout also stacks on a narrow viewport.
6. Use **Swap reviews** and compare again; these identical snapshots still have one persisting candidate. **Clear comparison** clears IDs/report without deleting reviews. During a read, **Cancel comparison request** discards the request/result without cancelling either job.

Metadata/model text is rendered as text. Severity/category/rule/path/group filters change only the view, with no HTTP mutation, rerun or changed denominator. Labels and usefulness feedback remain separate from comparison matching.

## VS Code

Package and install the client:

```sh
npm --prefix extension run package
```

Use **Extensions → Install from VSIX** with `extension/codetrace-local-review-0.9.0.vsix`, then reload if prompted. Open `/tmp/codetrace-stage7c2-demo` as a trusted local workspace. Set **CodeTrace: Service URL** to the printed address and **CodeTrace: Token File** to the absolute private token path. Run **CodeTrace: Open Local Review**.

1. Run **CodeTrace: Compare Saved Reviews**, entering the two UUIDs in baseline/candidate order. Expect a read-only report with the same counts, original finding IDs and disclosed matching rules as the dashboard/CLI.
2. Run **CodeTrace: Filter Findings**. Choose severity, category, rule, path text and comparison-group status. Choose **info** to hide the warning, while complete counts remain visible. **Clear Finding Filters** restores all findings/groups. These filters also affect the selected review tree/document and evidence picker.
3. Run **Open Comparison Finding Evidence** and select a side/finding. Source opens read-only after fresh retained-job and original-snapshot checks.
4. Browse/filter/page review history; comparison IDs stay pinned. **Refresh Review Comparison** reuses them. **Refresh Reviews** invalidates the report but keeps those IDs for an explicit comparison refresh. **Clear Review Comparison** clears both. The comparison progress notification offers cancellation.

Native documents contain plain text and no model-generated executable links. VS Code can retain already opened source/report copies independently of backend history.

## Changed source, changed results and deletion

Append a comment to the synthetic demo's `quantities.py`, then try opening comparison evidence again in each client. Expect a stale error and no newly opened source. Historical findings remain visible. Remove only that appended comment to restore the original saved fingerprint. Finish-time freshness in old results is historical, not continuous monitoring.

For a different result, edit the demo's handler and create another completed run:

```sh
python3 - <<'PY'
from pathlib import Path
path = Path('/tmp/codetrace-stage7c2-demo/quantities.py')
path.write_text(path.read_text().replace('    except:\n        pass\n', '    except ValueError:\n        raise\n'))
PY
backend/.venv/bin/codetrace-server reviews start "$repo_id" --data-dir /tmp/codetrace-stage7c2
changed_id='<third job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$changed_id" --timeout 30 --data-dir /tmp/codetrace-stage7c2
backend/.venv/bin/codetrace-server jobs compare "$baseline_id" "$changed_id" --data-dir /tmp/codetrace-stage7c2
```

Compare baseline versus `changed_id` in both clients. Expect one **resolved candidate**, zero candidate findings and a snapshot difference. Reverse IDs for one added candidate. This reports presence in saved results; it does not verify a bug fix. Exact coordinates/path/title/category/severity changes can yield added/resolved pairs. Duplicate keys remain ambiguous; there is no line-shift, rename or semantic matching. Inspect the original requested/effective reviewer/context, selected paths, skips and limits before interpreting any comparison.

Delete only a disposable completed run using its existing confirmed history control in one client. The other client does not receive a push notification: explicitly compare/refresh or request evidence. Expect `JOB_NOT_FOUND` and the active report cleared. Local deletion/retention changes and explicit history refresh invalidate that client's report. Dashboard pins remain; native confirmed history deletion resets the selected review and pins. Ordinary native history refresh and retention changes keep comparison IDs. Stop/restart preserves retained jobs, then reconnect and enter IDs again. No comparison or filter state is stored by the backend.

## Verification and checkpoint

```sh
npm --prefix dashboard test
npm --prefix dashboard run api:check
npm --prefix dashboard run build
CI=true npm --prefix dashboard run test:e2e
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix extension run package
CODETRACE_VSCODE_EXECUTABLE='/Applications/Visual Studio Code.app/Contents/MacOS/Code' CODETRACE_VSIX="$PWD/extension/codetrace-local-review-0.9.0.vsix" npm --prefix extension run test:vertical
```

Install Playwright Chromium once if needed, as described in [setup](setup.md). Tests own disposable services/repositories and use a synthetic model fixture, with no global Ollama/Codex change. The native host exercises registered commands programmatically; full manual picker-click, cancellation timing and assistive-technology coverage remain part of later usability work. [Status](status.md) records actual checks and limitations.

README/API/setup/architecture/privacy/database/stages and the extension README are updated. The [API reference](api.md) describes the unchanged comparison GET and existing evidence operations. See [decision 0014](decisions/0014-comparison-client-state.md) for client-state boundaries. Stop for owner testing/push; **8A evaluation datasets/jobs/metrics** is next. Suggested commit: `feat: compare saved reviews and filter findings in both clients`.
