# CodeTrace

Review saved Python changes locally, with findings and evidence shared between a browser dashboard, VS Code, and CLI.

CodeTrace is a **1.0.0 local MVP**: one explicitly started Python service serves the dashboard, owns the job queue and SQLite history, and provides the API used by every client. Deterministic review works without a model. Optional AI review uses a separately installed, explicitly selected local model.

![CodeTrace dashboard in dark mode](docs/screenshots/dashboard-dark.png)

## What it does

- Inspect staged, unstaged, and explicitly selected untracked Python changes independently.
- Run **PY001**, a deliberately narrow rule for newly introduced bare `except: pass`, or request structured local-model suggestions.
- Persist review jobs, findings, feedback and retry relationships; cancel work, compare saved runs, and manage retention/deletion.
- Open evidence only when its saved-input fingerprint still matches. Historical findings remain readable after source changes.
- Index saved Python definitions/imports/identifiers, search metadata, and preview bounded diff, AST or related-code context.
- Record explicit snapshot-bound human/AI-assisted self-reports. Missing or contradictory evidence stays **unknown**.
- Run and compare reproducible evaluations over 24 synthetic cases. Model quality requires explicit, complete human judgments.

The dashboard includes system/light/dark themes, keyboard navigation, responsive layouts, progress/error states, and separate review/evaluation comparisons. VS Code uses native trees, commands and read-only evidence documents. Evaluation controls live in the dashboard and CLI.

## Run locally

Development prerequisites: **Python 3.11+, Git, Node.js 22.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/)**. macOS is the release validation target; other POSIX systems are not yet release-validated. Windows, remote and virtual workspaces are unsupported.

From the project root:

```sh
sh scripts/setup-backend.sh
sh scripts/setup-dashboard.sh
backend/.venv/bin/codetrace-server start
```

Open **http://127.0.0.1:8765/**. Paste the token from the private file whose path the service prints. This token authorizes local repository access; keep it out of settings, screenshots and Git. Register only a trusted Git root. The service runs in the foreground; a second terminal can run:

```sh
backend/.venv/bin/codetrace-server --version
backend/.venv/bin/codetrace-server health
backend/.venv/bin/codetrace-server stop
```

Use the same `--data-dir DIRECTORY` on service commands when choosing separate state. The default macOS state directory is `~/Library/Application Support/CodeTrace`. See [setup and upgrades](docs/setup.md), [installing a built bundle](docs/install-bundle.md), and the [five-minute synthetic demo](docs/demo.md).

For VS Code, run `sh scripts/setup-dev.sh` and `npm --prefix extension run package`, then use **Extensions → Install from VSIX** with `extension/codetrace-local-review-1.0.0.vsix`. Configure the same Service URL and private Token File. The extension does not start the service. See the [extension guide](extension/README.md).

## How it works

```mermaid
flowchart LR
    Browser["React dashboard"] --> API["FastAPI on loopback · API 1"]
    Editor["VS Code extension"] --> API
    CLI["CLI"] --> API
    API --> DB[("Private SQLite · schema 9")]
    API --> Queue["One durable FIFO worker"]
    Queue --> Reader["Bounded Git / saved-file reader"]
    Reader --> Checks["PY001 / AST / index"]
    Reader --> Context["Explicit bounded context"]
    Context --> Model["Optional local model"]
    Checks --> Validate["Validate locations and inputs"]
    Model --> Validate
    Validate --> DB
```

A review captures a scope fingerprint, queues a job, recollects the exact inputs, runs the chosen reviewer, validates evidence, and commits its result atomically. Opening evidence checks current inputs again. Indexes and labels are separate from original findings. Evaluations create disposable synthetic workspaces and reuse production review/context services; they never execute repository code.

The [API reference](docs/api.md) covers all **58 operations / 46 paths**, request bodies, authentication, bounds, response/error examples and CLI equivalents. [Architecture](docs/architecture.md), [database operations](docs/database.md), and the [developer orientation](docs/developer-guide.md) explain the implementation.

## Verify and build

After setup, install test Chromium once with `cd dashboard && npx playwright install chromium`, then return to the project root:

```sh
sh scripts/check-project.sh --browser
npm --prefix extension run test:vertical
sh scripts/build-release.sh
```

The first command runs lint/format checks, backend and Git-reader tests, generated API verification, dashboard units/build, extension units, SDK integration and Chromium workflows. Native tests use an isolated VS Code profile and synthetic local services; the harness pins VS Code 1.148.0. The release builder creates wheels, source distributions, a VSIX, dependency constraints, notices and SHA-256 checksums under ignored `artifacts/`; it refuses an existing destination. Nothing is published.

See the [release record](docs/release.md) for actual checks, [contributing guide](CONTRIBUTING.md) for development, and [changelog](CHANGELOG.md) for the release scope.

## Limits and data handling

PY001 is one narrow heuristic, not a general Python analyzer. Local-model suggestions can be wrong. The 24-case corpus has implementation-authored draft labels and a public designated holdout; its scores are not independently established accuracy. The [evaluation protocol](docs/evaluation.md) records denominators, scoring methods and missing evidence. The earlier [real-model sample](docs/model-verification.md) is a small manual smoke test, not a benchmark.

Automatic agent capture is **unsupported** pending a separate opt-in validation. Labels are self-reports, not verified authorship. There are no automatic fixes, commits, pushes, cloud providers or repository test execution. Unsaved editor buffers are excluded.

Full source/diffs/prompts are transient, but finding text can quote source and retained metadata includes local paths/hashes. Deletion does not remove independent backups or open editor documents. The loopback service is for one trusted desktop user, not a multi-user or network deployment. Read [privacy and deletion](docs/privacy.md) before registering sensitive repositories.

## License

[MIT](LICENSE), copyright Hemant Soni. Dependencies, the editor and optional models retain their own terms; see [third-party notices](docs/THIRD_PARTY_NOTICES.md). No runtime or model weights are bundled.
