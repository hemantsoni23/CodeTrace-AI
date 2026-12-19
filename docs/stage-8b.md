# Stage 8B: evaluation comparison and hardening

Backend **0.17.0 / API 1 / schema 9**, dashboard **0.11.0**, extension **0.9.0**. This checkpoint compares saved evaluations through the dashboard, CLI and authenticated API. It adds one operation: **58 operations / 46 paths**. No migration or dependency is added.

## Test a comparison without a model

From the project root, update/build and start the service:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage8b
```

If port 8765 is occupied, stop the previous service or choose another `--port` and open that origin. For your existing history, stop the old service and restart the updated backend with its original data directory. Existing schema-9 data is preserved without a new migration or automatic backup. Previously queued jobs pinned to an older evaluator require explicit retry; completed reports remain historical results.

In a second terminal:

```sh
backend/.venv/bin/codetrace-server evaluations start python-review-v1 \
  --split all --idempotency-key stage8b-baseline --data-dir /tmp/codetrace-stage8b
baseline_id='<returned evaluation UUID>'
backend/.venv/bin/codetrace-server evaluations wait "$baseline_id" \
  --timeout 60 --data-dir /tmp/codetrace-stage8b
backend/.venv/bin/codetrace-server evaluations start python-review-v1 \
  --split all --idempotency-key stage8b-candidate --data-dir /tmp/codetrace-stage8b
candidate_id='<returned evaluation UUID>'
backend/.venv/bin/codetrace-server evaluations wait "$candidate_id" \
  --timeout 60 --data-dir /tmp/codetrace-stage8b
backend/.venv/bin/codetrace-server evaluations compare "$baseline_id" "$candidate_id" \
  --output /tmp/codetrace-stage8b-comparison.json --data-dir /tmp/codetrace-stage8b
```

Use a new export path. Repeating either unchanged submission key replays its original job; use a new key to create a new run. Both deterministic reports should have 24 completed cases and the draft proxy baseline of **8 matches / 1 false positive / 7 misses**. Corresponding quality deltas are zero; durations will vary. The comparison contains summaries and per-case coverage/identity/counts, not raw source, prompts or finding prose. CLI export creates a new 0600 file and refuses an existing destination.

Open `http://127.0.0.1:8765/`, connect using the printed private token-file location, then choose **Evaluations**. No registration is required.

1. Open the baseline in history and choose **Use selected evaluation as baseline**. Open the candidate and pin it as candidate. Alternatively paste their IDs.
2. Change history filters or page history; both pins stay selected. Choose **Compare evaluation reports**.
3. Inspect full selected-case/known-issue/clean/ambiguous denominators, execution/coverage and quality tables, configurations/environments, and individual case rows. Delta always means **candidate minus baseline**. Rates use percentage points for deltas; undefined values remain unavailable.
4. Use the view filter for issue/clean/ambiguous cases or changed coverage/context/counts. Full metrics stay unchanged. Timing alone does not mark a case changed.
5. Swap the roles and compare again to reverse signed deltas. Open either original evaluation to inspect its findings and hash-pinned source separately. Export the comparison if wanted.
6. Refresh evaluations or edit a judgment: the displayed comparison clears while pins stay selected. Other clients' changes require another explicit read. A deleted run produces a safe missing-run error and clears the previous comparison.

```mermaid
flowchart TD
    Pins["Explicit baseline and candidate IDs"] --> Read["One authenticated SQLite read transaction"]
    Read --> Reports["Original reports and current judgment revisions"]
    Reports --> Align["Same dataset, labels, selected cases and saved inputs"]
    Align --> Coverage["Execution, coverage, timing and context differences"]
    Align --> Method["Completed quality and same scoring method"]
    Method -->|eligible| Delta["Candidate minus baseline quality deltas"]
    Method -->|incomplete or different method| Unavailable["Show each side; withhold quality deltas"]
    Coverage --> View["Dashboard, CLI or JSON export"]
    Delta --> View
    Unavailable --> View
```

## Compare local-model context modes

Create two explicit local-model jobs using the [8A.3 setup](stage-8a-3.md), with the same dataset hash and case IDs, selecting diff_only/diff_ast/related as desired. A single-case smoke test is quick; it is not a full-corpus result. The runtime must already be configured/trusted with cloud features disabled and the exact GGUF tag installed. This checkpoint does not install, start or reconfigure it.

Model quality is unavailable while any eligible case lacks decisive human judgments. Inspect the source/labels and judge both runs in their original detail views, including explicit saves for empty finding lists. Refresh and compare again. Model-model quality deltas appear only when both runs are completely judged with the same human issue-assignment method. Uncertain/cleared judgments withhold aggregate quality. Both original automatic model metrics remain null; the comparison shows separate human quality.

A deterministic proxy and a fully judged model result use different scoring methods. Each side's available figures remain visible, but their quality deltas are withheld. Structural metrics still compare against the same selected inputs. No prose/coordinate matching, automatic ranking or semantic bug/fix inference is performed. A different model/context, backend version, budget, deadline or environment is disclosed as an observed difference, not a controlled causal effect.

## Alignment and recovery limits

- Runs must be distinct and have retained terminal reports. Failed/cancelled partial reports can expose execution/coverage differences; unfinished evaluations cannot yield aggregate quality deltas. Queued/running jobs and terminal jobs without reports are refused.
- Original dataset ID/version/hash/manifest must match, as must selected case IDs in dataset order, reader limits and available saved snapshot hashes. Different subsets are rejected rather than intersected. Different request splits that select the identical actual cases are allowed and disclosed.
- A missing snapshot from a failed case is explicitly unavailable; its peer's original hash stays visible. Complete results with inconsistent evidence, duplicate finding IDs or mismatched finding/case snapshots are refused. Corrupt/incompatible data is preserved and produces a safe error.
- Both reports and judgment revisions are read through one SQLite snapshot. Concurrent deletion/judgment writes become visible to the next comparison; the current response does not combine different database states. No database comparison row or shared-worker job is created.
- The 100-case dataset bound and full 4 MiB response bound apply; oversized responses fail without partial output. Comparisons read no installed bundle, repository source/Git, runtime or model. Later source inspection still requires the original hash-matching bundle.

## Hardening evidence

New API/unit/CLI/browser coverage exercises safe errors, auth/Origin/session reads, response bounds, mismatched selections/dataset versions/snapshots, duplicate finding identities, partial reports, ambiguous/undefined metrics, same versus mixed scoring methods, pending/uncertain/cleared decisions, coherent concurrent deletion/edits, restart/export and client cancellation/obsolete responses. The review polling unit test now advances a controlled timer instead of depending on a one-second real-time poll fitting inside a short lookup window. CLI evaluation error codes use an explicit safe allowlist; server messages remain generic.

The comparison scale check uses **prepared repeated synthetic metadata**, not 100 diverse labelled changes or real model inference. On the local arm64/Python 3.13 environment, two 100-case reports produced a **117,278-byte** comparison. Ten read/validate/encode samples with Python allocation tracing measured **58.71 ms median / 61.48 ms maximum**, with **4,073,261 bytes** of traced Python peak allocations. Tracing excludes native allocations; the sample does not measure source analysis, inference throughput, peak process memory, cold startup or statistical significance. It verifies bounded comparison behavior, not production performance.

See the [validation record](status.md), [API contract](api.md) and [comparison decision](decisions/0018-evaluation-comparisons.md). Draft labels, public held-out cases and local judgments are not independent ground truth; provenance remains unevaluated. History-based/staged Git fixture expansion, full light/dark/accessibility review, fresh-install/upgrade packaging and final portfolio/demo work remain release-readiness checks in **Stage 9**. Real Codex hook activation still needs its separate configuration opt-in.
