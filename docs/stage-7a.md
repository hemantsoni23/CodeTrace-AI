# Checkpoint 7A: explicit source labels and event contracts

Backend **0.10.0/API 1/schema 7**, dashboard/extension **0.7.0** add human/AI self-report labels for exact saved changes. Both clients expose source evidence; fixture tests exercise the neutral event contract and conservative snapshot/hunk mapping. **No real agent adapter or hook is enabled.** This completes 7A; 7B investigation and 7C comparison remain separate checkpoints.

## Upgrade and run without a model

Stop the previous CodeTrace service. Preserve its private data directory for history; schema 7 adds two metadata tables/indexes with a private pre-upgrade backup and does not rebuild review tables. Existing jobs/results/feedback/keys/context/index generations remain. No Ollama/model is needed or changed.

From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
python3 scripts/create-demo.py /tmp/codetrace-stage7a-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage7a
```

Choose a new demo directory. Creation stages synthetic baselines only inside the demo, without commits. CodeTrace itself does not stage/commit source. Open the printed service address, normally `http://127.0.0.1:8765/`, connect with its private token and register `/tmp/codetrace-stage7a-demo` explicitly. Use another port if an existing service owns that address.

## Dashboard walkthrough

1. Open **Provenance** with **Unstaged** selected. Both changed Python files start unknown. The adapter state explains that no capture is enabled.
2. Choose `quantities.py` in **Change to label**, keep **All changed after-side lines**, and select **Label as AI-assisted**. Its badge becomes `user_labelled_ai`. This is your self-report, with no inferred agent/model.
3. Expand **Source evidence · quantities.py**. Inspect exact file/scope fingerprints, label ID, range coverage and timestamp. Repeating the same action deduplicates instead of adding another row. Reload and reopen Provenance; the label persists.
4. On the same file, choose **Label as human**. The opposite report is retained and the summary becomes unknown/conflicting. Non-overlapping mixed reports and incomplete coverage are also disclosed. No label is treated as independent proof or a contribution percentage.
5. Under **Saved labels**, remove the newly created human label. Cancel once, then confirm. The AI self-report becomes visible again. Review retention/index clearing do not remove these labels; backups/open documents remain independent.
6. In **Reviews**, run the deterministic unstaged demo. PY001 still reports `quantities.py:4–5` with original source attribution unknown. **Inspect source labels · quantities.py** separately shows the matching self-report. The reviewing provider/model and source label are independent.
7. Edit/save `quantities.py` while the provenance page holds the old snapshot, then try labelling it. The stale request must fail; refresh before another label. The new snapshot starts unknown. Historical labels remain in Saved labels. Restoring byte-for-byte identical inputs can expose their old labels again, which is content binding rather than edit history.
8. Switch **Provenance scope** to staged. Unstaged labels do not leak across scope fingerprints. For untracked scope, select 1–20 files explicitly; changed selection changes the bound fingerprint.

Only collected Python changes with added after-side lines can be labelled. File-change labels cover those selected added lines, not every character of a whole source file. The dropdown offers available changed segments up to 1000 lines; CLI/API can choose another contiguous added range. Deletion-only, skipped source or excessive range segmentation stays unknown with a limitation.

```mermaid
flowchart TD
    Capture["Exact registered saved snapshot"] --> Match["Match scope, path and content hashes"]
    Label["Explicit human / AI-assisted label"] --> Validate["Validate added after-side target"]
    Validate --> Store[("Persist self-report metadata")]
    Store --> Match
    Match --> Coverage{"Evidence consistent across changed range?"}
    Coverage -->|Yes| User["user_labelled_human or user_labelled_ai"]
    Coverage -->|Missing, partial, conflicting or mixed| Unknown["unknown with evidence details"]
    Original["Original review result"] -. separate sidecar lookup .-> Match
    Fixture["Synthetic event mapping tests"] --> Limits["No real capture or recorded authorship claim"]
```

## CLI workflow

If registered in the browser, use its UUID. Otherwise register once:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage7a-demo --trust --name SourceDemo --data-dir /tmp/codetrace-stage7a
repo_id='<returned repository UUID>'
backend/.venv/bin/codetrace-server provenance show "$repo_id" --scope unstaged --data-dir /tmp/codetrace-stage7a
snapshot_hash='<returned scope snapshot_hash>'
backend/.venv/bin/codetrace-server provenance label "$repo_id" quantities.py --scope unstaged --snapshot-hash "$snapshot_hash" --label user_labelled_ai --data-dir /tmp/codetrace-stage7a
backend/.venv/bin/codetrace-server provenance show "$repo_id" --scope unstaged --snapshot-hash "$snapshot_hash" --data-dir /tmp/codetrace-stage7a
backend/.venv/bin/codetrace-server provenance list "$repo_id" --limit 20 --offset 0 --data-dir /tmp/codetrace-stage7a
```

To self-report only a specific changed range:

```sh
backend/.venv/bin/codetrace-server provenance label "$repo_id" quantities.py --scope unstaged --snapshot-hash "$snapshot_hash" --label user_labelled_human --line-start 4 --line-end 5 --data-dir /tmp/codetrace-stage7a
label_id='<returned source label UUID>'
backend/.venv/bin/codetrace-server provenance delete "$label_id" --yes --data-dir /tmp/codetrace-stage7a
```

Both line flags are required together. Each range must contain at most 1000 contiguous changed after-side lines. Omit both for all changed lines in that file. `provenance show --scope untracked --path 'new helper.py'` selects a path explicitly; repeat `--path` on the corresponding label command too. Historical `provenance list --snapshot-hash HASH` filters metadata without rereading source. Removal requires `--yes`; it deletes only the named active label. No raw source/model/agent/free-text note belongs in a label payload. See [API request/response details](api.md).

## VS Code workflow

Run `sh scripts/setup-dev.sh`, package with `npm --prefix extension run package`, and install `extension/codetrace-local-review-0.7.0.vsix`. Open the exact registered demo root and configure the same service URL/absolute token-file path.

- **CodeTrace: Show Source Labels** selects a current saved scope or selected review snapshot and opens read-only metadata. The selected review uses its original fingerprint and complete selected paths; stale input is refused.
- **CodeTrace: Label Saved Change** chooses scope, file change, target range and explicit human/AI self-report. Cancelling a picker stops submission. No fallback source/model is inferred.
- **CodeTrace: Remove Source Label** pages historical labels, then confirms deletion. It works with metadata even when the original source changed.

Both clients share label IDs/timestamps/metadata across restart. Closing/reconnecting the editor leaves the backend and labels intact. Opened documents remain historical; refresh before making another freshness claim.

## Event contract and limitations

7A exposes the neutral event/evidence schema through OpenAPI metadata. Adapter/version, event/workspace IDs, relative Python path, operation and timezone-aware observation time are validated. Optional agent/model names are independent; session identifiers are hashed. Raw source, prompts, transcripts and raw session IDs are rejected. The internal FixtureAdapter is unsupported and explicitly synthetic. It can normalize bounded transient pre/post text to exact-file/exact-hunk/unmapped/ambiguous metadata for tests, but fixture evidence cannot establish recorded_ai or mixed_recorded attribution. There is no public event-ingestion route or seeded demo event.

Exact hunk mapping requires matching pre/post hashes and operation/ranges. Staged scope, unsupported renames, missing hashes, moves, later edits and undo do not acquire invented line attribution; range disagreement/unchanged transitions are ambiguous. Mapping is capped at 64 KiB/1000 lines per side. It does not prove that every surviving character came from an agent or trace edit lineage. A real adapter will be investigated separately in 7B with current official documentation and explicit opt-in before configuration changes.

Limits: 500 labels and 500 internal fixture events/repository; at most 200 resolved segments/file; normal shared-reader/4 MiB response bounds. No automatic provenance retention is enabled. Deleting review history or clearing the index preserves labels/events; registration removal cascades them. Source/Git and independent backups stay separate. See [privacy](privacy.md), [database operations](database.md) and the [decision](decisions/0010-snapshot-source-labels.md).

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

The suites own disposable services/repositories and make no project commits. Tests cover labels/conflicts/partial coverage/stale input/scopes/untracked selection, auth/CSRF/bounds/privacy/cascade, fixture mappings, real CLI and schema-6 backup/history preservation. Browser/editor integration verifies shared metadata and restart behavior. Native prompt clicking is not fully automated; direct native source-label command/results are checked. See [status](status.md) for actual results.

Stop here for owner testing/push. Next is **7B: an agent capability investigation and optional adapter**, without assuming a reliable hook exists. Suggested commit: `feat: add snapshot source labels and provenance contracts`.
