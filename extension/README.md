# CodeTrace

Inspect registered Python repositories through your local CodeTrace backend.

CodeTrace provides a native change tree, separate staged/index and unstaged/saved scopes, snapshot diffs, and old/new changed-line navigation. Untracked source is inspected only when selected. Deterministic review jobs are available through the backend API/CLI; editor review controls, AI findings, and history views are planned.

Start the CodeTrace backend explicitly and register your trusted repository root through its dashboard or CLI. Open that exact root in a trusted local VS Code workspace. This client supports local macOS/POSIX initially; remote and virtual workspaces are unsupported.

In User Settings, configure **CodeTrace: Service URL** (default `http://127.0.0.1:8765`) and **CodeTrace: Token File** (absolute `access.token` path printed by the backend). Empty Token File uses the standard CodeTrace data directory. The token file must be a user-owned private regular file in a private directory; its value never belongs in settings, logs, or URLs.

Run **CodeTrace: Open Local Review** or **Refresh Changes**. Select a file for its read-only snapshot diff, or expand it for changed ranges. Unsaved buffers are excluded. Stale snapshots require refresh. Use **Reconnect to Backend** after a service restart/settings change and **Open Dashboard** to manage registrations.

Both clients share backend repository IDs, collection settings, and snapshot fingerprints. The editor follows its workspace rather than silently switching the dashboard's active selection. Exclusions and limits are registration settings. Defaults: 20 Python files, 512 KiB per file, and 200 KiB of combined old/new context per scope. Unsupported, excluded, conflicted, binary, symlink, and oversized content is skipped visibly.

The extension makes authenticated loopback HTTP requests, validates navigation paths locally, and does not execute repository code, modify Git state, or persist source. It packages no Python engine, model, token, or runtime dependency installer. Reconnecting or closing the editor never shuts down the backend. VS Code may retain already opened document contents independently.

The former Python Path/exclusion settings and Restart Engine command are retired. Diagnostics appear in the CodeTrace output channel.

Licensed under MIT; see the included LICENSE.
