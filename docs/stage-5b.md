# Checkpoint 5B: local-model controls and verification

Stage 5 adds optional local-model review to the shared backend. The dashboard and VS Code now let you explicitly inspect a local runtime, select an installed model, check readiness and submit saved Python changes. CLI/API controls from [5A](stage-5a.md) use the same jobs and findings. Backend 0.7.0/API 1/schema 4, dashboard 0.4.0 and extension 0.5.0 are the current versions.

The initial real-model sample ran Qwen2.5-Coder 7B on an Apple M4 with 24 GB memory. Four tiny synthetic runs completed in about 8–10 seconds each. It identified three intended issues but also warned on clean code and assigned misleading categories. Read the [full sample and manual judgment](model-verification.md); this is integration evidence, not a benchmark or accuracy guarantee.

## Start the runtime and CodeTrace

Stop the old CodeTrace service before upgrading, then run these from the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
sh scripts/setup-dev.sh
npm --prefix extension run package
```

Use your separately installed [Ollama](https://docs.ollama.com/). Configure it with cloud features disabled and use its loopback address. If you want a foreground instance, first quit any existing Ollama server using that port, then start it in its own terminal:

```sh
OLLAMA_NO_CLOUD=1 OLLAMA_NOHISTORY=1 OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=32768 ollama serve
```

Keep it open while reviewing. Download the model yourself in another terminal when ready:

```sh
ollama pull qwen2.5-coder:7b
```

Ollama manages the model in its own storage outside the project. The earlier project-local test installation was removed at the owner's request. CodeTrace setup scripts do not install/start Ollama or download models. Stop a foreground runtime with Ctrl-C when finished. Other local GGUF models using the supported Ollama contract can be selected by their exact installed tags; compatibility and quality need individual verification.

Create a fresh disposable demo and start CodeTrace in another terminal:

```sh
python3 scripts/create-demo.py /tmp/codetrace-stage5b-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage5b
```

Use an unused demo directory; the helper refuses an existing path. Open the service's printed address, normally `http://127.0.0.1:8765/`, and connect using its private token file. Register `/tmp/codetrace-stage5b-demo` with explicit trust. If using an existing CodeTrace data directory instead, preserve it and use the usual [upgrade/backup procedure](database.md). Schema 4 adds columns and preserves existing review history.

## Dashboard test

1. Open the demo's Changes page and select **Review unstaged snapshot**.
2. Choose **Local model** in Review provider. Start remains disabled until configuration is checked.
3. Enter `http://127.0.0.1:11434`, confirm that you trust the runtime and disabled cloud features, then **List installed local models**.
4. Explicitly choose `qwen2.5-coder:7b`, then **Check selected model**. No model is selected automatically. The optional deadline is 5–120 seconds; context budget is 1,024–16,384 bytes. Defaults are 90 seconds and 8,192 bytes. Changing settings requires another check.
5. Choose the saved scope and **Start local-model review**. A model run can report `waiting_for_model`, then validating/completed, or a safe failure. The browser can be closed while the backend continues.
6. Inspect provider, exact model, runtime, context bytes, attempts, latency and available token counts. Suggestions use LLM001 and unknown attribution. Open a finding's evidence; only matching saved inputs can be navigated. A model may return no findings or a questionable suggestion.
7. Reload or open the UUID from another client to see the persisted result. Existing feedback, history deletion and retention also apply to model findings.

Switching back to **Deterministic** enables PY001 without a runtime or model. That provider remains the default when entering the page. Configuration is held in the current form, while submitted job options persist with history.

```mermaid
sequenceDiagram
    actor Developer
    participant Client as Dashboard or VS Code
    participant API as Shared backend
    participant Runtime as Explicit local runtime
    Developer->>Client: Confirm local-only runtime and inspect
    Client->>API: Authenticated readiness request
    API->>Runtime: Version and installed model metadata
    API-->>Client: Supported exact tags, no source sent
    Developer->>Client: Select model and saved scope
    Client->>API: Submit explicit provider options
    API-->>Client: Durable job UUID
    API->>Runtime: Bounded changed-line context and JSON schema
    Runtime-->>API: Untrusted model answer
    API->>API: Validate schema, paths and supplied line membership
    API-->>Client: Persisted suggestions or safe failure
```

## VS Code test

Install `extension/codetrace-local-review-0.5.0.vsix` through **Extensions → Install from VSIX**. Open the trusted demo root. Set CodeTrace's Service URL and absolute Token File path to the same CodeTrace service; the runtime origin is a separate prompt.

Run **CodeTrace: Start Local Model Review**. Enter the runtime origin, accept the local-only/source-retention confirmation, explicitly select an installed tag, and choose staged, unstaged or explicit untracked files. The command checks installed-model readiness before submission and uses a 90-second deadline and 8,192-byte context budget. Empty model lists and runtime failures are explained; no alternate provider is selected. Use CLI or dashboard to customise the bounds.

The Reviews tree and read-only result document show the same backend job/result metadata. Select a finding to open validated after-side evidence. **Open Review by ID** can open the browser's UUID in this workspace. **Start Deterministic Review** remains a separate offline command. Closing VS Code leaves both independently started services running.

## Failure and freshness checks

- Stop your foreground runtime, then try model inspection: expect an unavailable-runtime error; deterministic review still works. CodeTrace does not start the runtime.
- Change the runtime origin/model/deadline/context budget in the dashboard: submission requires a fresh check. A late response from the old form cannot re-enable submission.
- Submit and cancel a pending model job: cancellation persists without partial findings. CodeTrace stops waiting; the separate runtime may continue computing.
- Change a reviewed file, then open an old finding: metadata remains, but stale evidence is refused. Retry of failed/cancelled/interrupted work preserves provider options and captures current saved inputs.
- Invalid model output is rejected atomically, with at most one output retry inside the original deadline. Timeout/runtime errors do not switch providers. No-checks outcomes are disclosed.

Review does not execute repository code or modify files/index. Model text can quote source and is retained with validated findings. Location validation does not establish correctness, category quality or injection resistance. Full prompts/raw responses are not retained. Backups and already opened documents are independent of history deletion.

## Verification and handoff

Run the deterministic suites without a model:

```sh
backend/.venv/bin/python -m unittest discover -s backend/tests
backend/.venv/bin/python -m unittest discover -s engine/tests
npm --prefix dashboard test
npm --prefix dashboard run build
npm --prefix dashboard run api:check
npm --prefix dashboard run test:e2e
npm --prefix extension test
npm --prefix extension run test:integration
npm --prefix extension run test:vertical
```

Native tests can use `CODETRACE_VSCODE_EXECUTABLE` to select an existing compatible executable, and an absolute `CODETRACE_VSIX` to test an installed package. Optional `CODETRACE_REAL_MODEL_ORIGIN=http://127.0.0.1:11434` runs the native model-result/evidence check against the already installed `qwen2.5-coder:7b`; it never downloads a runtime/model. The normal suite uses an explicitly synthetic runtime fixture.

See [verification status](status.md) for observed results. Stop here for owner testing/push. Next is **6A: incremental AST indexing**. Suggested commit: `feat: add optional local model review and client controls`.
