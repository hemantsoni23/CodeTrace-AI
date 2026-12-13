# Checkpoint 8A.2: persistent evaluation jobs and API

Backend **0.15.0/API 1/schema 8** adds persistent deterministic evaluation jobs, dataset manifests, reports and authenticated CLI/API lifecycle. There are **54 operations/43 paths**. Dashboard/extension remain **0.9.0**. Offline `evaluations datasets|dataset|run` still works without a service; new service commands use the running backend. No model, repository registration, new dependency or agent hook is needed.

This checkpoint also repairs the comparison browser test reported in [run 47139016247](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/47139016247). It now waits for the requested baseline review ID and loading completion before editing that review's finding filter. The previous assertion could act on the prior review while hash navigation was still loading. Existing runner/startup/history-completion/diagnostic workflow settings are preserved.

## Upgrade or start a disposable demo

For retained state, stop the old service before upgrading, preserve its private data directory and rerun setup. Restart against that same directory. A schema-7 database gets a private `.v7.*.bak` before the additive schema-8 migration. Registrations, reviews/keys/findings/feedback, index/context data, labels and retention settings are preserved. Older binaries will reject the upgraded database; recovery uses a preserved backup as documented in [database operations](database.md).

For a fresh demo, from the project root:

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage8a2
```

Choose a fresh data path and keep this terminal open. If port 8765 is occupied, add `--port 8872` to start; subsequent commands discover its port from the same data directory. Do not stop an unrelated service. The CLI reads its private token file automatically; no token belongs in command arguments or URLs.

In another terminal, inspect the running service's corpus:

```sh
backend/.venv/bin/codetrace-server evaluations catalog --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations catalog --dataset-id python-review-v1 --data-dir /tmp/codetrace-stage8a2
```

Expect **24 synthetic cases**, **16 development / 8 designated held-out**, and the draft-label/version/hash/limitation metadata. `catalog` describes the server's installed bundles. The older `datasets` and `dataset` commands inspect the CLI's local package offline. Catalog reads do not create persisted manifests; first submission does so atomically with its job.

## Submit, wait and inspect

```sh
backend/.venv/bin/codetrace-server evaluations start python-review-v1 --split all --idempotency-key stage8a2-demo-001 --data-dir /tmp/codetrace-stage8a2
evaluation_id='<returned evaluation UUID>'
backend/.venv/bin/codetrace-server evaluations wait "$evaluation_id" --timeout 60 --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations show "$evaluation_id" --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations list --status completed --split all --limit 20 --offset 0 --data-dir /tmp/codetrace-stage8a2
```

Submission pins the dataset SHA-256/version, original source-free case manifest, options and evaluator/matching-policy version. Default split is development; all/held_out require explicit selection. `start --timeout` controls a cooperative 1–300 second execution deadline (60 default), excluding time in the queue. Optional `--expected-sha256` binds submission to the hash you inspected in catalog. Unsupported model/source/import options are rejected.

Expect a queued/running job followed by completed, with `processed_cases=24`, `total_cases=24` and a nested `result`. The job and report share the UUID. The unchanged all-case baseline is **8 exact matches, 7 missed issues and 1 false positive**, plus one unscored ambiguous warning. All 15 selected known issues remain in denominators. A completed run exits 0 even with misses/false positives; inspect the [draft-label evaluation protocol](evaluation.md) before interpreting scores.

Run the identical start command with the same key again: expect the same UUID and retained result, without another evaluation. Reusing that key with a changed split/deadline/hash precondition returns IDEMPOTENCY_CONFLICT. List filters affect the list, not results or denominators. Lists omit reports and per-case manifests; show returns the full saved job.

Evaluation, review and index jobs share one FIFO worker, 100 pending and 1,000 total retained job capacity. Evaluation does not add review-history rows or repository registrations. The current dashboard has no evaluation controls yet; those follow in 8A.3.

## Private export and restart

```sh
evaluation_dir=$(mktemp -d /tmp/codetrace-8a2.XXXXXX)
backend/.venv/bin/codetrace-server evaluations show "$evaluation_id" --output "$evaluation_dir/evaluation-results.json" --data-dir /tmp/codetrace-stage8a2
python3 - "$evaluation_dir/evaluation-results.json" <<'PY'
import json
import sys
from pathlib import Path
job = json.loads(Path(sys.argv[1]).read_text())
print(job['id'], job['status'])
print(json.dumps(job['result']['metrics'], indent=2))
PY
```

The export is a new 0600 JSON file containing the job and nested report. Existing destinations/final symlinks are refused; rerun show with the same output path to verify EVALUATION_OUTPUT_EXISTS without overwriting it. Parent directories must exist. Raw source/diffs/prompts/private temporary roots and credentials are omitted. Source-free does not mean independently verified: labels remain draft and provenance rates remain unevaluated.

Stop only this demo service, then restart it in its service terminal:

```sh
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage8a2
```

In the other terminal, show the same UUID again. Expect the same saved report, dataset hash, finding IDs and timestamps. Reading it does not rerun fixtures or contact a model. Queued jobs survive restart; previously running work becomes interrupted, or cancelled when cancellation was already requested. There is no automatic per-case resume.

## Cancellation, retries and changed inputs

```sh
backend/.venv/bin/codetrace-server evaluations cancel "$evaluation_id" --data-dir /tmp/codetrace-stage8a2
```

These fixtures can finish quickly. Cancelling an already terminal job returns it unchanged. For queued work, cancellation is immediate; for running work it is requested durably and observed cooperatively. Automated tests hold a controlled collector to exercise running cancellation/shutdown reliably. An in-flight Git operation retains its existing 15-second bound, so cancellation/deadline is not a hard process kill.

If a separate evaluation is cancelled, failed or interrupted, retry its UUID explicitly:

```sh
retry_id='<an unsuccessful evaluation UUID>'
backend/.venv/bin/codetrace-server evaluations retry "$retry_id" --idempotency-key stage8a2-retry-001 --data-dir /tmp/codetrace-stage8a2
```

Expect a new linked job. Retry retains the original dataset hash/split/deadline and captures the installed evaluator. A changed/unavailable original bundle is refused; submit a new evaluation explicitly to choose changed data. Queued jobs also fail visibly before execution if their dataset or evaluator changed. Successful jobs cannot be retried through this command; submit a new run with a new key.

Timeout/case-failure jobs can retain partial reports with all selected known issues still counted. Fatal/invalid/oversized output has no retained result. Cancellation accepted just before final commit wins and discards a previously computed completed report. Graceful shutdown interrupts active work and preserves the queue. `wait` exits 2 for unsuccessful terminal jobs; a client waiting timeout is an error that does not cancel server work.

## Delete an owned finished run

```sh
backend/.venv/bin/codetrace-server evaluations delete "$evaluation_id" --yes --data-dir /tmp/codetrace-stage8a2
```

Queued/running jobs are protected; cancel and wait first. Deletion removes the active report/key, nulls surviving child retry links and removes the pinned manifest only if no other job references it. The bundled corpus remains available in catalog. A deleted UUID returns EVALUATION_NOT_FOUND, and its key can be used for a new submission.

Evaluation records are independent of review retention, index clearing and registration deletion. Exports and backups remain independent copies. Remove only your owned export when finished:

```sh
rm -- "$evaluation_dir/evaluation-results.json"
rmdir -- "$evaluation_dir"
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage8a2
```

## Verification and handoff

```sh
backend/.venv/bin/ruff check backend
backend/.venv/bin/ruff format --check backend
backend/.venv/bin/python -m unittest discover -s backend/tests -v
npm --prefix dashboard run api:check
npm --prefix dashboard test
npm --prefix dashboard run build
CI=true npm --prefix dashboard run test:e2e
npm --prefix extension test
npm --prefix extension run test:integration
```

Tests use disposable databases/services/workspaces, synthetic findings and no global model/agent changes. Coverage includes auth/Origin/CSRF/duplicate-key guards, pinning/idempotency/concurrent replay, FIFO/capacity across three job families, progress, cancellation/late-commit precedence, timeouts/partial results/size bounds, invalid/corrupt reports, retries/deletion/manifest collection, shutdown/restart, actual CLI/export and schema-7 backup/data preservation. Existing offline evaluations remain tested. [Status](status.md) records actual results; no new hosted pass is claimed before the owner pushes the changes.

README/API/setup/architecture/database/privacy/evaluation/stages/status and Mermaid diagrams are updated. See the [API reference](api.md) for addresses/bodies/responses/errors and [decision 0016](decisions/0016-persistent-evaluations.md). Stop for owner testing/push before **8A.3: dashboard evaluation controls and explicitly configured model evaluation/judgment**. Live Codex capture remains separately pending explicit opt-in. Suggested commits: `test: wait for selected review before filtering findings`, then `feat: persist evaluation jobs and reports through the local API`.
