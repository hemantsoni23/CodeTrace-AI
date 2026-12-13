# Stage 8A.3: dashboard and model evaluation controls

Backend **0.16.0 / API 1 / schema 9**, dashboard **0.10.0**, extension **0.9.0**. This checkpoint adds global dashboard evaluations, explicit local-model/context configuration, optional case subsets and human issue assignments. There are **57 HTTP operations / 45 paths**. No new dependency is required.

## Start and test without a model

From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage8a3
```

Open `http://127.0.0.1:8765/`, connect using the private token file printed by the service, then select **Evaluations** in the sidebar. No repository registration is needed. If another service owns port 8765, stop it before starting this one, or use a different `--port` and open that origin.

1. Keep **Offline PY001**, choose **All cases**, and leave **Cases to evaluate → Entire selected split**. Start the deterministic evaluation.
2. Inspect progress, then the completed report: 24 completed cases, 15 known issues, **8 exact matches / 1 false positive / 7 misses**. The corpus also produces one unscored ambiguous warning. These are outcomes against draft synthetic labels, not independent accuracy measurements.
3. Inspect a case's rationale, expected issues, findings, skips and **original synthetic source**. Source loads only on request and is rendered as text. Reports store no raw source/diff/prompt; model finding text can quote source.
4. Filter/page history; the selected run stays pinned. Refresh to observe changes made by other clients. Export creates a browser download containing the job, original report and current judgments. Browser download permissions follow your browser/OS settings; the CLI's new-file export uses mode 0600.
5. Try **Delete evaluation → Keep evaluation**, then confirm deletion if wanted. Only this evaluation and its judgments are removed; unreferenced stored manifest metadata is collected. Packaged fixtures, other runs, backups and independent exports remain.

```mermaid
flowchart TD
    Form["Dataset, split, case selection and provider"] --> Queue["Authenticated submission and shared FIFO"]
    Queue --> Fixture["Disposable synthetic Git workspace"]
    Fixture --> Static["PY001 and exact rule/anchor proxy"]
    Fixture --> Context["Diff, AST or isolated related index"]
    Context --> Model["Explicit installed local model"]
    Static --> Report["Saved report, coverage and execution metrics"]
    Model --> Unscored["Validated locations; quality unscored"]
    Unscored --> Report
    Report --> Inspect["Inspect pinned synthetic source and labels"]
    Inspect --> Judge["Revision-checked human issue assignments"]
    Judge --> Quality["Quality metrics only after all eligible cases are decided"]
```

## Try one local-model case

CodeTrace does not install, download, start or reconfigure Ollama. Use a runtime you have configured with cloud features disabled, and an exact installed GGUF model tag. The checkbox is your explicit confirmation; CodeTrace checks readiness metadata but cannot attest the runtime process or prevent independent network activity. No real model was used for the automated checkpoint tests.

In **New evaluation**, choose **Development**, **Cases to evaluate → new-bare-handler**, and **Explicit local model**. Enter the runtime origin, confirm its configuration, list installed models, choose an exact tag and **Check selected model**. Choose diff-only, diff+AST or related context, the byte budget, model-call deadline and total evaluation deadline (1–300 seconds). Start only after readiness succeeds. Changing runtime/model/budget/deadline settings requires another readiness check.

The same service operation is available through the CLI:

```sh
backend/.venv/bin/codetrace-server evaluations start python-review-v1 \
  --provider local_model --model qwen2.5-coder:7b \
  --runtime-url http://127.0.0.1:11434 --confirm-local-only \
  --context-mode diff_ast --max-context-bytes 8192 \
  --model-timeout 90 --timeout 120 --case new-bare-handler \
  --data-dir /tmp/codetrace-stage8a3
evaluation_id='<returned evaluation UUID>'
backend/.venv/bin/codetrace-server evaluations wait "$evaluation_id" \
  --timeout 150 --output /tmp/codetrace-8a3-model-result.json \
  --data-dir /tmp/codetrace-stage8a3
```

Use a new export path. The example tag must already be installed. `--case` is repeatable; omitting it runs the full requested split. API subsets are explicit IDs within the split, never custom source paths. A one-case smoke test is not a full dataset evaluation. Offline `evaluations run` remains deterministic and service-independent; model runs use `evaluations start` through the running API.

Inspect **Actual model and context for this case**: exact model/digest, runtime version, requested/effective context, byte count, selected context hashes/ranges/reasons, retry attempts and available token counters. Related mode builds a disposable index using production indexing/search/context services and only that case's tracked synthetic files. It reads no registered repository or existing index. For `outside-diff-contract`, unchanged `policy.py` is a related candidate; many other cases have no suitable related file and disclose a reduced effective mode. Findings remain limited to supplied changed after-side lines.

Observed model digest/runtime changes stop later cases. Each call retains the provider's bounded validation retry; the total evaluation deadline also bounds its await. Git/AST/index/context work observes cancellation cooperatively, so this is not a hard process kill. Invalid/incomplete output yields no partial findings for that case. Cancel, unsuccessful-run retry and restart behavior follow the [8A.2 lifecycle](stage-8a-2.md).

## Judge model findings

Model quality metrics start **Not scored**. LLM001 findings do not automatically match an expected issue, even at identical coordinates. For a completed model run:

1. Inspect original source and expected issue explanations for a non-ambiguous case.
2. Decide every finding: match one expected issue, false positive against the labels, or uncertain/needs label audit. Each issue receives at most one match; duplicate suggestions need their own false-positive or uncertain decision.
3. Save the case judgment. A case with no findings still needs an explicit save after inspection. Unmatched known issues become misses when judgments are complete.
4. Repeat for all eligible cases. Precision/recall/false-positive metrics remain null while any case is pending or any finding is uncertain. Ambiguous cases remain excluded. Failed/cancelled/incomplete evaluations do not publish human quality metrics.

Human judgments are local user decisions against implementation-authored draft labels. They do not establish independent review, ground truth, authorship accuracy or real-world model quality. Plausible findings outside the current labels should remain uncertain until the labels are audited separately.

Saving requires the current case revision. Concurrent/stale edits return a conflict; reload before deciding again. Clear removes a decision from scoring while retaining a small revision tombstone, preventing an old editor from overwriting a later save. Original reports remain immutable; judgments are separate and survive restart. Deleting the evaluation cascades its judgments. Historical results remain readable if packaged source changes, but source inspection refuses a different dataset hash.

## Upgrade and limits

Stop the old service, update the backend/dashboard, then start with the same data directory. Schema 9 adds only `evaluation_judgments`; an existing schema-8 database receives a private `.v8.*.bak` before migration. Reviews, registrations, indexes, provenance, retention, evaluation manifests/reports and submission keys remain. Empty/default evaluation requests preserve their 0.15.0 idempotency identity. Already queued jobs pinned to an earlier evaluator fail explicitly and require retry; completed reports stay readable. Keep the backup if rollback is needed; an older binary rejects schema 9.

The full job/report/judgment response remains bounded to 4 MiB, case decisions to 100 findings, corpus to 100 cases and source evidence to existing fixture limits. There is no custom dataset upload, automatic label editing, provenance measurement, automatic model ranking, native evaluation UI or live agent hook in this checkpoint. Cross-run evaluation comparison and broader hardening follow in **8B**. See [API details](api.md), [evaluation protocol](evaluation.md) and [validation record](status.md).
