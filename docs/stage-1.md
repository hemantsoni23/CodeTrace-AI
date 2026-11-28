# Stage 1: test the foundation

**Historical checkpoint:** the stdio setup and engine commands below describe Stage 1. Use the [3B walkthrough](stage-3b.md) for the current shared-backend extension; Python Path and Restart Engine are retired.

This checkpoint lets you inspect exactly which saved Python changes are staged or unstaged. It does not yet produce review findings or contact a model.

## Start the demo

From the project root:

```sh
sh scripts/setup-dev.sh
python3 scripts/create-demo.py /tmp/codetrace-stage1-demo
```

The demo command refuses to overwrite an existing directory. Choose another path if needed; use that same path in the debugger prompt. It creates a separate synthetic Git repository, stages an original `orders.py`, modifies its saved contents, and adds an untracked file. It makes no commits.

Open CodeTrace's project folder in VS Code. Choose **Run and Debug → Run CodeTrace Demo**, press **F5**, and enter the demo path. The new window is the **Extension Development Host**, with CodeTrace loaded from this project.

In that new window, open the Command Palette (**Cmd+Shift+P** on macOS), run **CodeTrace: Open Local Review**, and inspect the Changes view.

## Expected behaviour

| Action | Expected result |
| --- | --- |
| Inspect the tree | Separate Staged, Unstaged, and Untracked groups; repository/branch and engine-ready status are visible. |
| Click staged `orders.py` | Empty before side because the demo has no commit; after side has `total(price, quantity)`. |
| Click unstaged `orders.py` | Before has the original two-argument function; after adds `discount=0` and subtracts it. |
| Expand unstaged `orders.py` and click its range | The snapshot diff opens at the changed new-side line. |
| Click `new helper.py` in Untracked | An empty-before snapshot diff is shown; the file was not included in the other scopes. |
| Edit `orders.py` without saving, then refresh | The diff still shows saved content; the view reports excluded unsaved files. |
| Save the edit and refresh | Unstaged diff changes; the staged snapshot stays as originally indexed. |
| Run **CodeTrace: Restart Engine** | The engine reconnects and the change list returns. |

The diffs are read-only snapshots. You can edit the real file through VS Code's Explorer. To locate the demo from a terminal, use `git -C /tmp/codetrace-stage1-demo diff` for unstaged changes and `git -C /tmp/codetrace-stage1-demo diff --cached` for staged changes. CodeTrace must show the same before/after content.

For an extra deletion check, delete `orders.py` in the demo and refresh. The unstaged group should show a deletion. Its diff retains the old content, and clicking the deleted range opens the before snapshot rather than an invented current-file line.

## Automated verification

```sh
PYTHONPATH=engine/src python3 -m unittest discover -s engine/tests -v
npm --prefix extension test
```

For the actual editor integration test:

```sh
cd extension
npm run test:host
```

This downloads the test editor used by CI. To use an installed macOS editor, prefix the command with `CODETRACE_VSCODE_EXECUTABLE='/Applications/Visual Studio Code.app/Contents/MacOS/Code'`.

To validate a packaged copy, run `npm run package`, then repeat the host test with both `CODETRACE_VSCODE_EXECUTABLE` and `CODETRACE_VSIX=codetrace-local-review-0.1.0.vsix` set. The package is installed only in a disposable test profile.

## Checkpoint contents

Include the source/configuration files shown by `git status`: `.gitignore`, `.github/`, `.vscode/`, `LICENSE`, `README.md`, `docs/`, `engine/`, `extension/`, and `scripts/`. Dependency lockfiles belong to the checkpoint. Generated engine copies, compiled output, `node_modules`, VSIX files, planning documents, agent notes, and local backups are ignored.

Suggested commit message: `feat: add local workspace and change inspection`.

After your Stage 1 review and push, Stage 2 adds the first offline findings and local review history.
