# Initial local-model verification

Observed on **30 November 2026**. This small, manually judged sample checks the Stage 5 integration and exposes limitations. It is not the labelled evaluation system planned for Stage 8, a representative benchmark, a comparative model ranking or a security audit. The examples were fixed before running; the prompt was not adjusted to improve these results.

The project-local test installation was removed afterward at the owner's request. The recorded measurements remain historical; current setup uses separately installed Ollama with an owner-managed model download.

## Configuration

| Item | Recorded value |
| --- | --- |
| Machine | Apple M4, 24 GB unified memory, macOS 27.2.1, arm64; runtime reported Metal. |
| Runtime | Ollama 0.40.19, exact loopback origin `http://127.0.0.1:11434`. |
| Runtime settings | `OLLAMA_NO_CLOUD=1`, `OLLAMA_NOHISTORY=1`, one parallel request, project-local model directory; cloud-disabled startup confirmed. No login service. |
| Model | `qwen2.5-coder:7b`, Q4_K_M, 7.62B parameters; installed bytes 4,683,087,561. |
| Readiness-reported digest | `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364` |
| CodeTrace | Backend 0.7.0/API 1/schema 4; shared API/worker and normal validation. |
| Context | Numbered bounded changed-line excerpts, 8,192-byte maximum; no index/retrieval. |
| Generation | Non-streaming JSON schema, no tools, temperature 0, `num_ctx=32768`, `num_predict=4096`, `keep_alive=0`. |
| Deadline/retry | 90 seconds total including readiness and at most one invalid-output retry. All four runs used one attempt. |

The [official model listing](https://ollama.com/library/qwen2.5-coder:7b) supplies the model family, quantisation, size and Apache-2.0 license information. Runtime/model licenses are separate from CodeTrace's MIT license; neither is bundled in the VSIX. The runtime archive came from the [official v0.40.19 release](https://github.com/ollama/ollama/releases/tag/v0.40.19) and matched its published SHA-256 `c335802128e9ac33fc0599fa9da661c3d44fbe0dc0176bb6a2f4134386205942` before extraction. The runtime-reported model digest is recorded metadata, not proof that weights cannot change during a job.

## Fixed examples and observed results

Each case replaced `sample.py` in one disposable repository whose staged baseline was `value = 1`. Scope was unstaged. No commit was created, and no sample code was executed. Assertions checked that source and staged baseline remained unchanged after every review. CodeTrace's actual API submitted each job and its worker called the real runtime, validated the output and persisted the result.

| Case / intended judgment | Accepted suggestion | Manual judgment | Provider ms / job wall ms | Context bytes | Runtime prompt/output tokens |
| --- | --- | --- | --- | --- | --- |
| Clean addition function; expect no issue | “Unused function definition”, lines 1–2, security/info | Unsupported false positive: supplied context cannot establish that a public function is unused. Security category is misleading. | 9,471 / 9,672 | 291 | 244 / 125 |
| Constant zero divisor; expect division-by-zero warning | “Division by zero”, lines 2–3, security/warning | Identified the intended issue; category should be correctness. Suggested checks need human review. | 8,359 / 8,563 | 328 | 257 / 129 |
| Mutable list default; expect shared-state warning | “Mutable default argument”, lines 1–3, security/warning | Identified the intended issue; category should be correctness. It quoted a source fragment despite the instruction to avoid quoting. | 9,425 / 9,611 | 339 | 262 / 156 |
| Bare except/pass; expect hidden-failure warning | “Potential exception handling without specific exception type”, lines 1–5, security/warning | Flagged overly broad catching; category was misleading and proposed `except Exception` remains broad. It did not clearly explain silent suppression/implicit None. Range was valid but imprecise. | 8,425 / 8,613 | 383 | 274 / 135 |

All four jobs completed, with one accepted finding each. Schema/location validation passed; that does not validate the conclusions or categories. Provider latency excludes snapshot/context collection; job wall time includes submission and local processing. Each request used `keep_alive=0`; this is not a sustained-throughput measurement. Peak memory, energy use, larger-context behaviour and concurrent workloads were not measured. One run per case does not establish repeatability or rates.

The exact synthetic after-side inputs were:

```python
# clean
# sample.py, lines 1–2
def add(left, right):
    return left + right
```

```python
# division_by_zero: sample.py, lines 1–3
def normalize(value):
    scale = 0
    return value / scale
```

```python
# mutable_default: sample.py, lines 1–3
def remember(value, items=[]):
    items.append(value)
    return items
```

```python
# suppressed_exception: sample.py, lines 1–5
def load(work):
    try:
        return work()
    except:
        pass
```

Case headings/comments above are explanatory and were not included in the submitted files. Copy the function bodies without those comments. Each file ends with a newline.

## Client and failure evidence

A separate real dashboard run used the zero-divisor case. The UI required local-only confirmation, listing, explicit tag selection and readiness before submission. The completed job exposed model/runtime/context/token metadata and opened matching lines 2–3. Its provider latency was 8,746 ms, 328 context bytes, one attempt, 257/129 runtime-reported tokens. Browser layout and highlighted source were inspected.

A final installed 0.5.0 VSIX test also read a real Qwen review through the shared API, checked matching result identity and opened validated source in the native host. Provider time was 11,629 ms; the source/index remained unchanged. The wider host test covered browser-created identity/feedback across a backend restart and confirmed the backend survived editor exit. Native selection decision logic has unit coverage; the automated native prompt-click attempt was interrupted, so that interaction is left to the documented manual walkthrough.

Deterministic CI uses synthetic runtime responses, clearly distinguished from inference. Unit/integration cases cover unavailable runtime, missing/cloud models, redirects/encoded/oversized bodies, proxy/credential isolation, invalid schema/path/line output, the single retry limit, timeout, cancellation, safe persisted failure, restart/migration preservation and provider-configured retries. These are separate from the four real-model observations.

Follow the [5B walkthrough](stage-5b.md) to reproduce the client flow. For the fixed cases, create a fresh disposable repository, write `value = 1` to `sample.py`, run `git init` and `git add sample.py` there, then replace its working file with one function above. Register that root, submit **unstaged** local-model reviews using the recorded bounds, and judge the findings. Models/runtimes can change; record the exact version/digest and disclose every result, including failures and empty output.
