# CodeTrace

Inspect registered Python repositories through your local CodeTrace backend.

CodeTrace provides a native change tree, separate staged/index and unstaged/saved scopes, snapshot diffs, and old/new changed-line navigation. Untracked source is inspected only when selected. The native Reviews tree supports deterministic PY001 reviews, progress/cancel/retry, filtered/paginated persisted history and open-by-ID. A read-only review document shows finding IDs, counts, skips, limitations, and unknown source attribution. History controls include explicit finding feedback, confirmed deletion and global opt-in retention; optional AI remains planned.

Start the CodeTrace backend explicitly and register your trusted repository root through its dashboard or CLI. Open that exact root in a trusted local VS Code workspace. This client supports local macOS/POSIX initially; remote and virtual workspaces are unsupported.

In User Settings, configure **CodeTrace: Service URL** (default `http://127.0.0.1:8765`) and **CodeTrace: Token File** (absolute `access.token` path printed by the backend). Empty Token File uses the standard CodeTrace data directory. The token file must be a user-owned private regular file in a private directory; its value never belongs in settings, logs, or URLs.

Run **CodeTrace: Open Local Review** or **Refresh Changes**. Select a file for its read-only snapshot diff, or expand it for changed ranges. Unsaved buffers are excluded. Stale snapshots require refresh. Use **Reconnect to Backend** after a service restart/settings change and **Open Dashboard** to manage registrations.

Both clients share backend repository IDs, collection settings, and snapshot fingerprints. The editor follows its workspace rather than silently switching the dashboard's active selection. Exclusions and limits are registration settings. Defaults: 20 Python files, 512 KiB per file, and 200 KiB of combined old/new context per scope. Unsupported, excluded, conflicted, binary, symlink, and oversized content is skipped visibly.

The extension makes authenticated loopback HTTP requests, validates navigation paths locally, and does not execute repository code, modify Git state, or persist source. It packages no Python engine, model, token, or runtime dependency installer. Reconnecting or closing the editor never shuts down the backend. VS Code may retain already opened document contents independently.

The former Python Path/exclusion settings and Restart Engine command are retired. Diagnostics appear in the CodeTrace output channel.

Licensed under MIT; see the included LICENSE.

Run **CodeTrace: Start Deterministic Review**, choose staged/unstaged or 1–20 explicit untracked files, then inspect the Reviews tree. **Open Review by ID** opens the same run created in the dashboard. Select a finding or use **Open Finding Evidence** for checked after-side source navigation. **Cancel Review** is cooperative; **Retry Review with Current Saved Inputs** creates a linked new job for failed/cancelled/interrupted work. **Open Review in Dashboard** opens a credential-free job link.

Evidence requests use the stored scope fingerprint and every selected untracked path. Changed inputs require a new review; historical findings remain available, but source/diff is not stored for reconstruction. Already opened source views remain immutable historical documents. Selected pending runs poll once per second; disconnect/workspace changes stop polling without cancelling the backend job. After an ambiguous submission failure, refresh recent reviews before submitting again. History/feedback controls require backend 0.6.0/API 1 with history/feedback/retention capabilities.

Use **Filter Review History**, **Next Review History Page**, and **Previous Review History Page** for older runs. The selected run stays pinned outside the current page/filter. **Rate Finding** stores Useful / Not useful / Unresolved independently of original results; refresh/open synchronises ratings changed elsewhere. Feedback is not evaluation ground truth.

**Delete Selected Review** and **Clear Finished Review History** show a modal scope confirmation. Queued/running jobs are protected; cancel and wait before individual deletion. Findings, ratings and submission keys cascade; retry children lose the deleted parent link. Registrations/source/Git files remain; backups/open documents are independent. **Configure Global Review Retention** enables age/count deletion across all repositories at startup and about every minute between jobs. Blank limits disable pruning; upgrade defaults are disabled. No full source/diff/prompt is stored in history.

Backend 0.7.0 adds optional local-model review. Run **CodeTrace: Start Local Model Review**, enter the exact loopback runtime origin, confirm trusted local-only configuration, explicitly choose an installed GGUF tag, then choose saved scope. Readiness is checked before submission; defaults are a 90-second total deadline and 8,192-byte changed-line context budget. Empty/unavailable models fail transparently; no runtime/model is downloaded or provider substituted. The deterministic command remains available without a model.

Open model runs by ID or through Reviews to inspect provider/model/runtime/context/attempt/token metadata and validated LLM001 evidence. Model suggestions can be wrong and can quote source in retained finding text. No model/runtime is bundled or installed. See the project’s `docs/stage-5b.md` walkthrough and `docs/model-verification.md` initial sample; the M4/24 GB sample found a false positive and misleading categories.
