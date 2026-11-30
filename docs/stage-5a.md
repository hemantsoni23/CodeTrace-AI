# Checkpoint 5A: optional local-model foundation

Backend 0.7.0/API 1/schema 4 adds the provider contract, a bounded Ollama-compatible local adapter, readiness inspection, validated model suggestions and review CLI options. At this checkpoint, dashboard 0.3.1 and extension 0.4.1 could read these results by ID while their start forms submitted deterministic reviews. Model selectors/readiness controls and real-model verification were reserved for 5B. This describes the 5A checkpoint; [5B](stage-5b.md) now completes the controls and real-model verification.

## Upgrade and use the offline path

Stop your existing service before upgrading its environment. Reuse its data directory; the additive schema-4 migration creates a private pre-upgrade backup and preserves jobs, findings, feedback, retry relationships and idempotency keys. No history tables are dropped/rebuilt. Retention policy is unchanged.

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage5a-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage5a
```

Choose a fresh demo name if it already exists. Keep the service terminal open. The existing [4C walkthrough](stage-4c.md) still works without a model. Deterministic PY001 review remains the default and makes no runtime calls.

## Prepare a local runtime explicitly

5A supports the documented Ollama API with installed **GGUF** models. Other runtimes need compatible API/version/model metadata; no compatibility claim is made without testing. Model/agent identity are independent; this feature does not inspect Codex transcripts or infer authorship.

Install a trusted runtime/model separately only if you want model review, respecting its hardware needs and model license. CodeTrace never installs, pulls or chooses a model automatically. With Ollama already installed and no competing Ollama instance, the documented foreground local-only configuration is:

```sh
OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve
```

Follow [Ollama's local-only configuration](https://docs.ollama.com/faq) when using its desktop/background service instead. The confirmation flag below means you have configured and trust that runtime. CodeTrace uses only an exact `http://127.0.0.1:PORT` origin, with no proxies, redirects or token forwarding; it cannot attest what that separate process does internally. Cloud/remote entries and unsupported model metadata are excluded.

Inspect readiness in a second project terminal (no repository code is sent):

```sh
backend/.venv/bin/codetrace-server reviews provider --runtime-url http://127.0.0.1:11434 --confirm-local-only --data-dir /tmp/codetrace-stage5a
```

Without a runtime, expect MODEL_RUNTIME_UNAVAILABLE, while deterministic reviews remain usable. A reachable runtime returns its version and supported installed names/digests/sizes, with state model_not_selected. Choose an exact returned name, including its tag; CodeTrace does not add `:latest` or guess aliases.

## Submit and inspect a model review

Register the demo and use the returned UUID:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-stage5a-demo --trust --name ReviewDemo --data-dir /tmp/codetrace-stage5a
repo_id='<returned repository UUID>'
model_tag='<exact installed model tag>'
backend/.venv/bin/codetrace-server reviews provider --model "$model_tag" --confirm-local-only --data-dir /tmp/codetrace-stage5a
backend/.venv/bin/codetrace-server reviews start "$repo_id" --scope unstaged --provider local_model --model "$model_tag" --confirm-local-only --data-dir /tmp/codetrace-stage5a
job_id='<returned job UUID>'
backend/.venv/bin/codetrace-server jobs wait "$job_id" --timeout 120 --data-dir /tmp/codetrace-stage5a
backend/.venv/bin/codetrace-server jobs show "$job_id" --data-dir /tmp/codetrace-stage5a
```

`--runtime-url` selects another exact loopback origin; default is port 11434. `--model-timeout` is an integer 5–120 seconds, default 90, covering readiness and any invalid-output retry. `--model-context-bytes` is 1,024–16,384, default 8,192. Saved scope/path/fingerprint behavior is unchanged; untracked review still needs explicit `--path`. Rerunning an unchanged submission with the same idempotency key reopens its original job. Retry of an unsuccessful run preserves provider/model options and captures fresh saved inputs; no fallback occurs.

Open the Job ID in **Reviews → Open review by ID** or VS Code **CodeTrace: Open Review by ID**. Model, runtime version, readiness-reported digest, context scope/bytes, attempts, latency and final-attempt token counts are disclosed. Missing runtime counters show unavailable. Validated suggestions use LLM001; PY001 remains the deterministic rule. Findings may be warnings or informational suggestions. Opening evidence still requires the original scope fingerprint.

## Expected behavior and limits

| Case | Result |
| --- | --- |
| No selected model/configuration or no local-only confirmation | Request validation error; no model job is accepted. |
| Runtime absent, redirecting, encoded or oversized | Safe runtime failure; no raw error body, provider fallback or partial result. |
| Missing/remote/cloud/unsupported model | Not available/not local; no download or alias substitution. |
| Empty/skipped/deleted-only evidence | Explicit no-checks result; no readiness/generation call. |
| Invalid JSON/schema, invented path/range, omitted or unchanged-only evidence | Reject the whole answer, retry once, then MODEL_OUTPUT_INVALID if still invalid. |
| Deadline | MODEL_TIMEOUT; one total deadline covers readiness and both possible attempts. Collection/context-building have their existing separate bounds. |
| Cancel/shutdown while waiting | Cancellation/interruption is persisted, CodeTrace closes its wait/connection, and no partial findings persist. Runtime computation may continue independently. |
| Edits after capture | Existing worker preconditions and finish-time/evidence freshness checks apply. |
| Restart | Provider/model configuration persists with the job. Queued work resumes with its fingerprint; running work is interrupted or honours cancellation. |

Context is bounded changed-line data, not AST retrieval or whole-repository analysis. It prioritises after-side lines around the first 200 added positions per file, then bounded before-side windows from up to 200 hunks (up to 20 old changed lines plus nearby context per hunk). Byte limits may exclude additional content/files; skips and truncation are visible. Line-location validation accepts only lines actually supplied, within an added-line-overlapping after-side range.

The adapter requests schema-constrained non-streaming JSON, no tools, temperature zero, a 32,768-token runtime context window and at most 4,096 generated tokens. These are starting bounds, not measured hardware/quality claims or a tokenizer guarantee. Runtime/model compatibility and resource use require real-model verification. Token counts describe only the final valid response; an invalid first attempt can consume additional unreported tokens. Provider latency excludes snapshot/context collection; job timestamps show the broader duration.

Model text is untrusted and may quote code despite the prompt. Validated titles/descriptions/suggestions are retained in history, so short source excerpts can persist in that text. Full prompt, raw response, thinking text and dedicated source/diff snapshots are not stored. Use existing feedback/deletion/retention controls; independent backups/open documents remain separate. A validated location does not prove the suggestion is correct, and prompt wording cannot guarantee injection resistance. Source attribution remains unknown.

## Verification and checkpoint

```sh
backend/.venv/bin/ruff check backend
backend/.venv/bin/ruff format --check backend
backend/.venv/bin/python -m unittest discover -s backend/tests
npm --prefix dashboard run api:check
npm --prefix dashboard test
npm --prefix dashboard run build
npm --prefix dashboard run test:e2e
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix extension run test:vertical
```

Provider tests use a synthetic Ollama-contract server and a separately labelled FixtureProvider. They test transport, schema/evidence validation, bounded retry, cancellation, migration and actual CLI integration. They do not run a real model or establish detection quality. The local standard runtime locations/default port were absent during implementation; no model was installed or selected. See [status](status.md) for actual results and [API reference](api.md) for the new operation and request fields.

Suggested commit: `feat: add bounded local-model review provider foundation`.

Stop for owner testing/push. Next is **5B**: dashboard/editor provider controls and explicit installed-model selection, followed by a real local-model sample and manual judgment with recorded configuration/hardware/limitations.
