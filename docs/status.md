# Current status

Stage 1 and checkpoint **2A** are implemented. The first end-to-end review milestone remains 4B; the next checkpoint is **2B: migrations and repository registration/change routes**. The [stage plan](stages.md) separates those future features from the current service foundation.

## Checkpoint 2A

The standalone backend provides a versioned local API, explicit foreground CLI start/health/schema/stop, private token/discovery files, process locking, browser sessions, Origin/CSRF/Host checks, request bounds, and safe structured errors. It does not read repositories or use a database/model. The Stage 1 extension continues to use stdio until its later HTTP migration.

Verified locally on 28 November 2026:

| Check | Result |
| --- | --- |
| Locked backend setup | Passed using `scripts/setup-backend.sh` and `backend/uv.lock`. |
| Backend API/authentication/files/client/lifecycle tests | 33 passed, including real temporary loopback services. |
| CLI lifecycle and failure paths | Start/health/schema/stop, port and lock conflicts, abrupt crash/restart, and session invalidation passed. |
| Backend formatting and lint | Ruff checks and formatting passed. |
| Existing Python engine regression suite | 22 passed. |
| Existing TypeScript/process/navigation suite | 8 passed; extension compilation passed. |
| Hosted CI | Backend job configured for Python 3.11/3.13; not executed on a hosted runner here. |

Dependencies are locked to the versions used locally, including FastAPI 0.165.0, Uvicorn 0.54.0, Pydantic 2.14.4, and the current Starlette/HTTPX2 test harness. Python 3.13.7 was used for local execution; the declared Python 3.11 minimum awaits the configured CI matrix. Windows backend support and independent security review are not claimed.

Follow the [2A walkthrough](stage-2a.md) to test the service. The [API contract](api.md) and [decision record](decisions/0001-local-service.md) describe the boundaries and current limitations. No Stage 2B repository access or dashboard has been implemented.

## Stage 1 foundation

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

The Stage 1 inspector has no review/history/model features. The separate 2A backend adds only service/authentication and credential/discovery state. Repository persistence, review jobs/rules, indexing, feedback, provenance, and the dashboard remain [later checkpoints](stages.md).

Verification environment: macOS, Python 3.13.7, Git 2.50.1, Node 22.18.0, VS Code 1.148.0. Declared minimums are Python 3.11 and VS Code 1.95; the full minimum-version matrix remains unverified. Hosted CI is configured but has not been run.

Known limitations:

- Only saved, UTF-8 Python source is inspected; there is no review of unsaved buffers.
- Symbolic links, submodules, binary files, conflicts, exclusions, and oversized content are skipped explicitly.
- Rename metadata parsing has a synthetic unit test; history-based rename/detached-HEAD integration coverage is deferred. Tests/demo use temporary repositories with staged baselines and no commits.
- Snapshot collection can race concurrent filesystem edits. The UI identifies displayed data as a collected snapshot and asks for refresh after editor changes.
- Manual keyboard, theme, multi-root, and untrusted-workspace UX checks remain useful before public release. Initial support is local macOS.

Use the [Stage 1 walkthrough](stage-1.md) to test this checkpoint before committing. Nothing has been staged, committed, pushed, or published by the implementation agent.
