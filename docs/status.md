# Current status

**Stages 1–3 (including 2A/2B and 3A/3B) are implemented.** Next is **4A: persistent review jobs and one deterministic AST rule**. The first end-to-end review milestone remains 4B; no review jobs, findings, model integration, indexing, feedback, or provenance are implemented in the current source tree.

## Checkpoint 3B

The extension is now an HTTP client of the shared local backend. It validates a fixed loopback origin and private token file, checks API/capability/instance compatibility, matches the exact canonical workspace to an existing registration, and makes read-only API requests. Metadata drives the tree; opening tracked source requires its fingerprint precondition. Local path and old/new line validation remain in place. Reconnect/configuration/workspace changes invalidate pending work; editor exit never owns service shutdown.

Both TypeScript clients import `contracts/api.d.ts`, generated from the existing OpenAPI schema. No backend API route or database migration was added. The extension is 0.2.0; backend 0.4.0/API 1/schema 1 are unchanged. The stdio client, Python launcher/dispatcher/CLI, and protocol-only tests were removed after parity checks; `engine/` remains the backend's Git/snapshot library. Packaging includes no Python engine or credential.

Verified locally on 28 November 2026:

| Check | Result |
| --- | --- |
| Extension HTTP/navigation suite | 13 tests passed: address/credential boundaries, authentication, pagination/canonical matching, schema/bounds/redaction, cancellation/deadline, restart, alias rebinding, and navigation. |
| Actual backend integration | Passed: cookie-authenticated and editor IDs/fingerprints, both scopes, stale preconditions, disconnect, restart/session revocation, persisted registration, and safe removal. |
| Actual VS Code development host | Passed on 1.148.0 with an owned real backend: source-free metadata, matching cookie-client fingerprints, staged/unstaged diffs, new/deleted hunk navigation, untracked inspection, stale rejection, reconnect, final source/index unchanged, and backend ready after editor exit. |
| Installed VSIX smoke | Passed for 0.2.0 in an isolated profile/extensions directory, including absence of an engine directory and the same editor checks. |
| Backend regressions | 67 tests passed. |
| Shared Git library | 19 repository tests passed; five legacy dispatcher/protocol tests were retired with their implementation, with transport coverage replaced by HTTP/integration/host tests. |
| Dashboard regressions | 11 unit/component tests and 3 actual Chromium workflows passed; production build passed. |
| Setup/contracts/package | Locked backend setup rebuilt the library without its obsolete CLI; shared type drift check, TypeScript compile, and HTTP-only VSIX packaging passed. |
| Documentation/package contents | 18 Markdown files/links/fences, eight Mermaid diagrams, and ten API JSON examples checked. Packaged MIT license matches; no Python engine or credential is included. |
| CI | Extension job now prepares the shared backend and runs API integration before host/package checks. Hosted execution is not claimed here. |

The [3B walkthrough](stage-3b.md) contains manual checks, the concise stage summary, package validation, and remaining scope. The editor follows its selected workspace without mutating dashboard active selection. Already opened VS Code documents may retain source independently of cleared client maps. Full trust/multi-root/minimum-version/platform/accessibility matrices remain release work.

## Checkpoint 3A

The same-origin React dashboard now supports connection/session restoration, authenticated service status, explicit repository trust, paginated registration lists, shared selection, metadata-only removal, registration settings, saved-change scopes, old/new hunk navigation, collection notes, and fingerprint-based stale rejection. Untracked source is read only after explicit selection. Pending reads are cancelled on selection changes; expired sessions discard the workspace. Source is escaped text and is not written to browser storage.

The backend serves the built shell/assets with same-origin CSP and host/origin checks; the API retains its stricter CSP. Missing builds do not disable API/CLI usage. Generated TypeScript contracts come from backend OpenAPI and are checked for drift. Setup and frontend watch builds use the same backend origin; no CORS exception or second browser-facing server was added.

Verified locally on 28 November 2026:

| Check | Result |
| --- | --- |
| Backend regression suite | All 67 tests passed, including six dashboard hosting/boundary cases. |
| Dashboard unit/component suite | 11 tests passed: credential/CSRF handling, API version/network errors, path encoding, escaped source, stale/late responses, untracked opt-in, and session-expiry propagation. |
| Browser integration | 3 Chromium tests passed against a real disposable backend: registration, both tracked scopes, skips, untracked selection, stale refresh, switching/removal, reload/logout/expiry, keyboard skip link, and 390px layout bounds. |
| Visual check | Native browser inspection of the demo diff and the generated mobile screenshot completed. |
| Setup/build | Backend locked setup and dashboard clean npm install/type check/production build passed. |
| API contracts | Generated browser types match backend OpenAPI; the existing 15 API operations are unchanged. |
| Backend lint/formatting | Ruff passed, including schema export and browser fixture scripts. |
| Documentation | Eight Mermaid diagrams and ten API JSON examples parsed; Markdown links/fences checked. |
| CI | Dashboard install/contract/unit/build/browser job added; hosted execution is not claimed here. |

See the [3A walkthrough](stage-3a.md) for manual testing. The extension subsequently moved to HTTP in 3B. No review job or model integration is included. The source-checkout/editable-package setup is supported; standalone Python wheel distribution remains release work.

## Checkpoint 2B

The backend now has private SQLite migrations, repository registration with explicit trust, stored root/Git identity, multiple registrations, shared selection, paginated metadata, scope-separated snapshots, configurable exclusions/limits, and metadata-only removal. Change responses omit source; diff responses include bounded ephemeral content and an optional fingerprint precondition. CLI commands cover the same workflows plus offline database backup.

At 2B, the backend imported the engine as a local package and the extension bundled the same source over stdio. The latter path is now retired by 3B. No Git/review business logic is duplicated in clients. Database backups/rollback and removal semantics are documented; corrupt, unrecognised, or newer schemas are preserved rather than silently replaced.

Verified locally on 28 November 2026:

| Check | Result |
| --- | --- |
| Backend API/storage/client/lifecycle suite | 61 tests passed, including actual loopback CLI processes and synthetic Git repositories. |
| Migration and backup coverage | New schema/restart, successful upgrade, failed migration rollback, newer-schema rejection, private backup and metadata restore passed. |
| Repository behaviour | Trust/authentication, multi-repo selection/pagination/restart, scope/fingerprint correctness, untracked opt-in, skips/bounds, safe deletion, and root/Git replacement checks passed. |
| Shared engine suite | 24 tests passed, including expected reference absence versus actual Git failure. |
| Existing VS Code development-host smoke | Passed after shared-reader changes: scopes, diff/hunk, untracked inspection, restart, source/index unchanged. |
| TypeScript/process/navigation suite | 8 tests passed; extension compilation passed. |
| Backend lint/formatting | Ruff checks passed. |
| API documentation | All 15 operations match generated OpenAPI; 10 JSON examples parse. |
| Documentation diagrams | Six Mermaid diagrams parsed; local links and code fences checked. |
| Hosted CI | Configured for Python 3.11/3.13 and extension checks; not executed on a hosted runner here. |

The [API reference](api.md) covers every implemented endpoint and request/response contract. Use the [2B walkthrough](stage-2b.md) to test registration, inspection, restart, backup, and removal. The [database guide](database.md) describes failure/rollback handling.

## Extension CI launch fix

The macOS extension job failed before startup because `@vscode/test-electron` 2.5.2 expected `Contents/MacOS/Electron`; current VS Code bundles use `Contents/MacOS/Code`. The dependency and npm lockfile now select 3.1.0, which resolves the executable from the app bundle metadata ([upstream fix](https://github.com/microsoft/vscode-test/issues/349)). CI already uses the required Node 22.

The eight TypeScript tests and a fresh-download `npm run test:host` passed locally with VS Code 1.148.0 on macOS arm64, without an executable override. The smoke covered scopes, diff/hunk navigation, untracked inspection, restart, and unchanged source/index content. A clean `npm ci` and VSIX packaging also passed. The updated hosted workflow still needs to run after the owner pushes this fix.

## Existing foundations

Stage 1 implemented trusted editor selection, isolated Python stdio, staged/index versus saved/disk snapshots, diff/range navigation, exclusions/limits, and local packaging. Its original 22 Python tests, 8 TypeScript/process tests, development-host smoke, and installed-VSIX smoke passed at that checkpoint. Two additional shared-reader metadata tests brought the suite to 24 at 2B. After retiring five stdio/dispatcher tests in 3B, 19 shared-reader tests remain, alongside the new HTTP/host suites.

Checkpoint 2A introduced explicit loopback service lifecycle, token/discovery/lock files, typed API/schema, browser sessions, Origin/CSRF/Host checks, safe errors, and bounded requests. Its original 33 backend tests passed. Those authentication/lifecycle checks are retained in the expanded 2B suite. Registrations persist across restart; browser sessions do not.

## Environment and limitations

Local execution uses macOS, Python 3.13.7, Git 2.50.1, Node 22.18.0, and VS Code 1.148.0. The backend is version 0.4.0 with API version 1 and database schema 1. Python 3.11 and VS Code 1.95 minimums are declared; their complete matrix remains unverified locally. Backend support initially targets macOS/POSIX.

- Only saved UTF-8 Python source is inspected; unsaved buffers are excluded.
- Unsupported, binary, conflicted, symlink, excluded, and oversized content is skipped explicitly.
- History-based rename/detached-HEAD integration fixtures remain a gap. Rename metadata and invalid UTF-8 filename display have synthetic coverage; tests/demo do not create commits.
- Registration config is fixed at creation; changing it currently requires explicit removal/re-registration. Active selection is shared state, while inspection routes always use an explicit repository ID.
- Filesystem edits can race collection. Fingerprints identify collected input and can reject stale subsequent diff requests; they are not an atomic filesystem snapshot or proof of authorship.
- In-flight reads may complete after metadata removal. Backup copies retain historical registration metadata until separately deleted.
- Basic dashboard keyboard and mobile checks passed. Full accessibility/theme audits, editor multi-root/untrusted-workspace UX, additional platforms, and independent security review remain release work.
- Dashboard filesystem/selection updates require explicit refresh. Chromium was tested; other browser engines remain unverified.

No project files have been staged, committed, pushed, or published by the implementation agent.
