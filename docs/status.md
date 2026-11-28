# Current status

The working tree contains the **Stage 1 foundation**: MIT licensing, VS Code commands/native tree, trusted local workspace selection, versioned Python stdio engine, separate staged/unstaged saved snapshots, explicit untracked inspection, diff display, changed-line navigation, limits/exclusions, and focused tests.

Stage 1 implementation is complete and ready for owner testing. Verified locally:

| Check | Result |
| --- | --- |
| Development setup from the lockfile | Passed; dependency installation, engine/license preparation, and TypeScript compilation. |
| Python unit/integration suite | 22 tests passed. |
| TypeScript/protocol/process/navigation suite | 8 tests passed. |
| VS Code development-host smoke test | Passed: staged/disk contents, diff, hunk navigation, untracked inspection, restart, and unchanged source/index. |
| Installed VSIX smoke test in an isolated profile | Passed against the packaged files. |
| Package contents and license | MIT text matches root LICENSE; later-stage engine modules and local planning/backup files are absent. |

The demo has been created locally at `/tmp/codetrace-stage1-demo` for the owner's walkthrough. Other machines can recreate it using the documented script. Test execution on 28 November 2026 used the environment listed below.

The source tree for this checkpoint does not include AST review rules, persistence, model providers, feedback, or provenance. These will be delivered in the [later stages](stages.md).

Verification environment: macOS, Python 3.13.7, Git 2.50.1, Node 22.18.0, VS Code 1.148.0. Declared minimums are Python 3.11 and VS Code 1.95; the full minimum-version matrix remains unverified. Hosted CI is configured but has not been run.

Known limitations:

- Only saved, UTF-8 Python source is inspected; there is no review of unsaved buffers.
- Symbolic links, submodules, binary files, conflicts, exclusions, and oversized content are skipped explicitly.
- Rename metadata parsing has a synthetic unit test; history-based rename/detached-HEAD integration coverage is deferred. Tests/demo use temporary repositories with staged baselines and no commits.
- Snapshot collection can race concurrent filesystem edits. The UI identifies displayed data as a collected snapshot and asks for refresh after editor changes.
- Manual keyboard, theme, multi-root, and untrusted-workspace UX checks remain useful before public release. Initial support is local macOS.

Use the [Stage 1 walkthrough](stage-1.md) to test this checkpoint before committing. Nothing has been staged, committed, pushed, or published by the implementation agent.
