# Checkpoint 7C.1: saved-review comparison API and CLI

Backend **0.13.0/API 1/schema 7** adds comparison of two retained completed runs from one repository registration. The API has **46 operations/37 paths**; dashboard/extension remain **0.8.0**. No new dependency, migration, model or agent setup is needed. Comparison UI and finding filters follow in **7C.2**. The separate Codex lab remains inactive and live validation still needs explicit configuration approval.

## Upgrade and run

Stop the previous service, preserve its private data directory if keeping history, rerun setup and restart. A schema-7 database needs no migration; earlier schemas use the existing backup/migration path.

From the project root:

```sh
sh scripts/setup-backend.sh
python3 scripts/create-demo.py /tmp/codetrace-stage7c1-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage7c1
```

Choose fresh demo/data paths. The demo creates synthetic staged baselines without commits. Leave the service running. In another terminal, register the demo and save its returned UUID:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage7c1-demo --trust --name CompareDemo --data-dir /tmp/codetrace-stage7c1
repo_id='<returned repository UUID>'
backend/.venv/bin/codetrace-server reviews start "$repo_id" --data-dir /tmp/codetrace-stage7c1
baseline_id='<returned job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$baseline_id" --timeout 30 --data-dir /tmp/codetrace-stage7c1
```

Expect one PY001 warning at quantities.py:4–5. Submit another intentional run (the CLI generates a new idempotency key) without changing the files:

```sh
backend/.venv/bin/codetrace-server reviews start "$repo_id" --data-dir /tmp/codetrace-stage7c1
candidate_id='<second job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$candidate_id" --timeout 30 --data-dir /tmp/codetrace-stage7c1
backend/.venv/bin/codetrace-server jobs compare "$baseline_id" "$candidate_id" --data-dir /tmp/codetrace-stage7c1
```

Expect baseline_findings=1, candidate_findings=1 and persisting=1, with other group counts zero. Original finding UUIDs differ; the report references each side's ID. The matching policy is exact_location_title_v1, candidate_only true, with both full original runs and matching limits. The service does not re-read source or run a review to compare history.

## A changed result

Edit only the synthetic demo's handler:

```sh
python3 - <<'PY'
from pathlib import Path
path = Path('/tmp/codetrace-stage7c1-demo/quantities.py')
path.write_text(path.read_text().replace('    except:\n        pass\n', '    except ValueError:\n        raise\n'))
PY
backend/.venv/bin/codetrace-server reviews start "$repo_id" --data-dir /tmp/codetrace-stage7c1
changed_id='<third job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$changed_id" --timeout 30 --data-dir /tmp/codetrace-stage7c1
backend/.venv/bin/codetrace-server jobs compare "$baseline_id" "$changed_id" --data-dir /tmp/codetrace-stage7c1
```

Expect one resolved candidate, zero candidate findings, and snapshot_hash listed in input_differences. Here “resolved” only means the warning is absent from that saved result. It does not verify the program or prove a fix. Reverse the IDs to see an added candidate. Identical IDs fail with COMPARISON_SAME_RUN. A queued/failed/cancelled run is not treated as an empty successful result.

Try inserting a comment above the original handler and reviewing it separately: shifted coordinates produce one added and one resolved candidate. Renamed paths or changed normalized titles/categories/severities likewise do not match. Duplicate comparison keys are ambiguous groups, not arbitrary pairs. Existing history filters (`jobs list --repository-id`, `--scope`, `--status`, `--created-from`, `--created-before`) help choose runs; comparison itself uses all retained findings, without a filtered denominator.

```mermaid
sequenceDiagram
    participant CLI
    participant API
    participant DB as Saved review history
    CLI->>API: GET reviews/compare with baseline and candidate UUIDs
    API->>DB: Begin one read transaction
    DB-->>API: Both completed runs and bounded findings
    API->>API: Compare versioned candidate keys and disclose differences
    API-->>CLI: Original results, groups, counts and matching limits
    Note over API,DB: No comparison write or current source/model call
```

## What to inspect

The response retains both jobs' repository/scope/path/hash/base-ref/policy data, requested provider/context and actual result model/digest/runtime/context selection. Coverage, skipped files, limitations and historical freshness are visible. Differences in these inputs/configurations do not become measured quality, accuracy or authorship claims. Source labels and usefulness feedback do not affect matching; unknown authorship remains unknown.

The exact key contains rule/version/path/side/start/end/category/severity and a casefolded, whitespace-collapsed title. Snapshot-bound finding fingerprints, UUIDs and explanatory prose are not cross-run keys. Groups are deterministic and one-to-one only when each side has a single candidate. Group counts and original finding totals have distinct meanings for duplicates. At most 100 findings per run/200 groups and a 4 MiB response are allowed; excess/incompatible data fails without truncation.

Comparison is historical and works if current files are unavailable. It does not validate current evidence. Use the existing original-job scope/hash navigation checks before opening source. Stop/restart preserves runs and comparison results can be recomputed. Once a job is explicitly deleted or pruned, comparing it returns JOB_NOT_FOUND. Reports already exported are independent copies; the backend stores no comparison. Original model text can quote source, so handle saved JSON like saved job output.

The [API reference](api.md) documents the exact address, authentication, query, response fields, examples and errors. No dashboard/native comparison control is added by this checkpoint; their existing inspection/review workflows remain compatible.

## Verification and handoff

```sh
backend/.venv/bin/python -m unittest discover -s backend/tests -v
npm --prefix dashboard run api:check
npm --prefix dashboard run build
npm --prefix extension run test:integration
```

Tests use disposable repositories/services and synthetic findings, with no project commits, real model call or enabled agent hook. [Status](status.md) records actual results. Stop for owner testing/push before **7C.2**: comparison controls and finding filters in both clients. Suggested commit: `feat: compare saved review candidates through API and CLI`.
