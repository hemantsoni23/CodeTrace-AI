# CodeTrace

A local-first VS Code extension for inspecting Python Git changes before a commit.

**Current milestone: Stage 1 — workspace and change inspection.** A Python engine reads staged and saved unstaged snapshots over a local stdio connection. The extension shows changed files, changed ranges, and before/after diffs. Review findings, persistence, models, and recorded provenance are later milestones.

## Try it

Prerequisites: VS Code 1.95+, Python 3.11+, Git, and Node.js 22+ for development. Initial support targets local macOS workspaces.

```sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage1-demo
```

Open this project in VS Code. In **Run and Debug**, select **Run CodeTrace Demo**, press **F5**, and accept the demo directory when prompted. In the new Extension Development Host, run **CodeTrace: Open Local Review** from the Command Palette.

You should see:

- **Staged:** `orders.py` contains the original function from the index.
- **Unstaged:** `orders.py` adds a `discount` parameter in the saved file.
- **Untracked:** `new helper.py` is listed separately and inspected only when selected.

Click a file to open its read-only snapshot diff. Expand a changed file and click a range to navigate to the changed lines. Edit a file, save it, and use **CodeTrace: Refresh Changes** to collect another snapshot.

The demo creates a temporary repository and an index baseline without making a commit. Setup and tests do not stage, commit, or push this project's files. See the [Stage 1 walkthrough](docs/stage-1.md) for expected output and additional checks.

## Stage 1 behaviour

- Trusted local Git workspace selection, including a choice for multi-root windows.
- Explicit staged/index and unstaged/disk separation, including repositories without an initial commit.
- Native change tree, snapshot diffs, and old/new changed-line navigation.
- Explicit untracked inspection and visible skip reasons for unsupported or excluded files.
- Workspace path validation, symlink exclusions, bounded Git commands, and source limits.
- Versioned JSON-lines protocol, interpreter diagnostics, explicit restart, and graceful shutdown.

Snapshots use saved files. Unsaved editor buffers are excluded. Limits are 20 Python files, 512 KiB per file, and 200 KiB of combined old/new source per scope. The extension does not execute repository code, change its index, or make network requests during inspection.

## Tests

```sh
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix extension test
```

Real editor integration test on macOS:

```sh
cd extension
CODETRACE_VSCODE_EXECUTABLE='/Applications/Visual Studio Code.app/Contents/MacOS/Code' npm run test:host
```

The editor test uses a disposable profile and repository. It checks scope contents, diff display, range navigation, untracked inspection, restart, and unchanged source/index content. Without an executable override, the runner downloads a test editor.

## Local package

```sh
npm --prefix extension run package
```

Use VS Code's **Extensions → Install from VSIX** to install `extension/codetrace-local-review-0.1.0.vsix`. The package contains the engine and MIT license, but requires an existing Python 3.11+ interpreter. Set **CodeTrace: Python Path** if `python3` is unavailable to your editor.

[Setup](docs/setup.md) · [Architecture](docs/architecture.md) · [Protocol](docs/protocol.md) · [Privacy](docs/privacy.md) · [Delivery stages](docs/stages.md) · [Status](docs/status.md)

Licensed under [MIT](LICENSE). Copyright © 2026 Hemant Soni.
