# Checkpoint 8A.1: reproducible evaluation foundation

Backend **0.14.0/API 1/schema 7** adds a bundled 24-case synthetic dataset, exact deterministic scoring and an offline evaluation CLI. Dashboard/extension remain **0.9.0**, with **46 unchanged HTTP operations/37 paths**. This checkpoint does not create persistent evaluation jobs or dashboard results; **8A.2** adds service persistence/API/lifecycle next. Live Codex capture remains disabled independently.

## Install and inspect

From the project root:

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server evaluations datasets
backend/.venv/bin/codetrace-server evaluations dataset python-review-v1
```

Existing locked environments can also update offline from cached dependencies with `uv sync --project backend --locked --offline`. No new dependency or database migration is required. Evaluation works while the service is stopped. It does not read the access token, discover a service/data directory or contact Ollama. Git must be installed; the source reader and rule implementation are the existing production components.

The list should show **24 cases**, split **16 development / 8 designated held-out**, with **14 issue / 7 clean / 3 ambiguous cases** and **15 known issues**. Metadata includes MIT, dataset version/SHA-256, draft labelling provenance and explicit limitations. Inspection returns case labels/rationales/expected anchors and paths without dumping source.

These are AI-assisted implementation-authored draft labels, not independently reviewed ground truth. The public designated held-out split has been exercised in regression testing and is not a blinded benchmark. The [evaluation protocol](evaluation.md) explains scoring and the needed independent review.

## Run and export

Start with development cases:

```sh
backend/.venv/bin/codetrace-server evaluations run python-review-v1
```

Expect a completed JSON report with **16 selected cases**, exact rule/anchor matches, missed issues, skips and limitations. Development is the default so routine work does not silently evaluate the designated holdout. Each case gets a fresh temporary Git index/worktree, cleaned afterward; no commit is made and fixture source is never executed.

For the complete acceptance sample, create a fresh private output directory and explicitly select all cases:

```sh
evaluation_dir=$(mktemp -d /tmp/codetrace-8a1.XXXXXX)
backend/.venv/bin/codetrace-server evaluations run python-review-v1 --split all --timeout 60 --output "$evaluation_dir/evaluation-results.json"
python3 - "$evaluation_dir/evaluation-results.json" <<'PY'
import json
import sys
from pathlib import Path
report = json.loads(Path(sys.argv[1]).read_text())
print(report['status'])
print(json.dumps(report['metrics'], indent=2))
PY
```

Expect **24 completed cases, 0 failures, 8 exact matches, 7 missed known issues and 1 false positive**. One additional warning is unscored because its case is ambiguous. All 10 returned finding locations are valid; 8 files/cases have skips/no checks. A completed execution exits 0 despite the misses: this is an evaluation report, not an assertion that the reviewer found everything.

`--split held_out` explicitly runs only its 8 cases. Keep development and held-out results separate when assessing tuning. This implementation supports the deterministic provider only; no model or context-mode comparison is implied. Known issues beyond PY001 stay in recall denominators. Provenance rates remain null/unevaluated.

The output file is 0600, with no raw source/diff/prompt/credential or absolute temporary root. Run the same command with the same output destination again: expect `EVALUATION_OUTPUT_EXISTS`, exit 1, with the original file unchanged. Use a new filename/directory for another run. Reports have UUIDs/times and measured durations, so they are not byte-identical exports. Matching policy and dataset/configuration identify what was evaluated.

## What to test

1. Inspect the per-case `intentional-suppression` false positive and `ambiguous-recovery` unscored warning. Check their rationales in `evaluations dataset` rather than interpreting every warning as a bug.
2. Inspect `context-limit`, `invalid-syntax`, `binary-python`, `deleted-only` and `rename-only`. Check skips/no-checks separately from execution failures. The known issue in the limited-context case remains missed.
3. Inspect unsupported issue kinds such as `removed-validation`, `inclusive-boundary` and `outside-diff-contract`; the deterministic rule should not claim it reviewed those semantics.
4. Confirm the regular dashboard/VS Code history did not gain evaluation jobs or registrations. These commands use shared Python services offline, not the running API. Existing client workflows remain compatible.
5. Optionally choose a very small `--timeout` to exercise cooperative interruption on a slow machine. Check execution status and not-run cases; undefined metric denominators are null. A deadline is checked at bounded Git/AST boundaries and is not a hard process kill. Keyboard cancellation is handled while a case is executing; hard termination can leave no report.

Delete only your owned export when finished:

```sh
rm -- "$evaluation_dir/evaluation-results.json"
rmdir -- "$evaluation_dir"
```

Service retention/backups do not remove exports. No runtime/model or hook configuration needs cleanup.

## Automated verification and handoff

```sh
backend/.venv/bin/ruff check backend
backend/.venv/bin/ruff format --check backend
backend/.venv/bin/python -m unittest discover -s backend/tests -v
npm --prefix dashboard run api:check
npm --prefix extension run test:integration
```

The new tests cover strict dataset/path/anchor bounds, draft/split metadata, duplicates/partial/invalid/generic-rule scoring, null denominators, retained misses after failure/cancellation, actual reader/rule behavior across all 24 cases, actual synthetic rename/deletion metadata, no network/source execution, cleanup, private export/no overwrite, safe errors and CLI independence from service state. The existing CI backend matrix discovers them automatically; no workflow change is needed. [Status](status.md) records actual results.

README, API/setup/architecture/privacy/database/status/stages and the [evaluation protocol](evaluation.md) are updated. See [decision 0015](decisions/0015-evaluation-foundation.md). Stop for owner testing/push before **8A.2: persistent evaluation jobs and API lifecycle**. Suggested commit: `feat: add synthetic evaluation corpus and offline scoring CLI`.
