# Install the CodeTrace 1.0.0 local bundle

This guide is also copied into the generated release directory as INSTALL.md. The bundle is prepared locally; it is not a claim of Marketplace/PyPI publication or a signed/notarized installer.

## Requirements and integrity

Use a local macOS/POSIX desktop with Git and Python 3.11+; macOS is the validated release target. VS Code 1.95+ is optional. The packaged backend already includes the built dashboard, so running it needs no Node.js, uv, cloud account or model. Windows and remote/virtual workspaces are unsupported.

From the directory containing the artifacts, check the manifest against a trusted copy of its checksums:

```sh
shasum -a 256 -c SHA256SUMS
```

Checksums detect changed files; they are not a signature or proof of publisher identity. `release.json` records versions, sizes and hashes. Install both local project wheels explicitly in a new environment, avoiding similarly named packages on a registry:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -c runtime-constraints.txt ./codetrace_engine-0.1.0-py3-none-any.whl ./codetrace_backend-1.0.0-py3-none-any.whl
.venv/bin/codetrace-server --version
.venv/bin/codetrace-server start
```

The installer may download the pinned third-party Python dependencies. For an offline installation, first prepare a trusted wheelhouse for the target Python/platform and install with `--no-index --find-links /path/to/wheelhouse` and the same constraints. Source distributions are included for inspection/rebuilding; prefer the wheels to run the release.

## Connect and test

Open the service's printed `http://127.0.0.1:8765/` URL. Read its private `access.token` file locally and paste the value into the connection form. Register a trusted local Git repository. Choose an unstaged Python change and start deterministic review; newly introduced bare `except: pass` yields PY001. The backend never executes that repository's code or tests.

In a second terminal, use the same data directory as the running process:

```sh
.venv/bin/codetrace-server health
.venv/bin/codetrace-server evaluations start python-review-v1 --split all --idempotency-key first-evaluation
```

Use the returned UUID with `evaluations wait UUID --timeout 60`, then `evaluations show UUID`. The synthetic dataset needs no registered repository or model. Draft labels do not establish production accuracy.

Install `codetrace-local-review-1.0.0.vsix` using VS Code **Extensions → Install from VSIX**, then configure the same Service URL and absolute Token File path. Open the registered trusted repository and use **CodeTrace: Open Local Review**. The extension does not own the backend lifecycle. Local-model review is optional and requires a separately configured runtime and explicitly selected installed model.

## Upgrade and rollback

Stop the old service using its own CLI and data directory. Make an offline `backup`, retain the old application environment and token privately, then install into a separate environment and start with the same data directory. Never run two versions against one state directory. Version 1.0.0 uses API 1/schema 9; upgrading from 0.17.0 needs no migration. Older supported schemas receive a private pre-migration database backup. Future/invalid schemas fail visibly.

For rollback, stop the new service first. If the schema is unchanged, use the retained old environment after checking that version's compatibility. If it changed, restore the matching pre-upgrade database while stopped and keep the matching private token; never downgrade a newer schema in place. Backups do not include external repository files or model weights.

## Stop, remove data and uninstall

```sh
.venv/bin/codetrace-server stop
```

Uninstall the extension in VS Code. Remove the dedicated Python environment and release directory when no longer needed. This does not delete state. The default macOS state is `~/Library/Application Support/CodeTrace`; POSIX defaults are `$XDG_STATE_HOME/codetrace` or `~/.local/state/codetrace`. An explicit `--data-dir` overrides them.

While stopped, remove only the CodeTrace data directory you intentionally selected to erase registrations, history, evaluations, labels, indexes, tokens, discovery and backups stored there. Review/export/backup copies elsewhere and open editor documents are independent; deletion is not forensic erasure. Repository source/Git state and separately installed Ollama/models are not removed by uninstalling CodeTrace. No agent hook is installed by this release. If you separately opted into a lab hook, restore that exact configuration's private pre-change copy before removing its adapter; inspect the configuration rather than deleting unrelated hooks.
