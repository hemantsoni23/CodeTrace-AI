# CodeTrace

Inspect Python Git changes locally in VS Code.

**Stage 1** provides a native change tree, separate staged/unstaged snapshots, before/after diffs, and changed-line navigation. Review findings, AI integration, and history are planned for later stages.

Requires a trusted local Git workspace and Python 3.11+. Set **CodeTrace: Python Path** if `python3` is unavailable. The package includes a Python standard-library engine and never installs dependencies or models.

Run **CodeTrace: Open Local Review**. Click a file to inspect its snapshot diff, expand it to navigate to changed ranges, and use **Refresh Changes** after saving further edits. Untracked files are shown separately and read only when selected. Unsaved buffers are excluded.

Limits: 20 Python files, 512 KiB per file, and 200 KiB of combined old/new source context per scope. Excluded, conflicted, binary, and unsupported files show skip reasons. Symbolic links are excluded. Only local desktop workspaces are supported initially, with verification on macOS.

Inspection does not execute repository code, modify Git state, store source on disk, or make network requests. Read-only snapshots remain in editor/process memory until closed or the extension exits.

Use **CodeTrace: Restart Engine** after changing the interpreter or exclusion settings. Diagnostics are available in the **CodeTrace** output channel.

Licensed under MIT; see the included LICENSE.
