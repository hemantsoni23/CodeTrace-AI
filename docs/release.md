# 1.0.0 local release record

Prepared **19 December 2026** for owner review. **Stage 9A (usability/install/upgrade) and 9B (demo/documentation/release handoff) complete the bounded local MVP.** Nothing is staged, committed, tagged, pushed or published by this work. Automatic live agent capture is unsupported; the separately approved/configured 7B.2 validation remains optional, not a released feature.

## Compatibility and contents

| Component | Version / contract |
| --- | --- |
| Backend, dashboard, VS Code extension | 1.0.0 |
| Internal Git-reader library | 0.1.0 |
| HTTP API | 1; 58 operations / 46 paths |
| SQLite schema | 9; no migration from 0.17.0 |
| Evaluation corpus | python-review-v1; 24 synthetic cases, draft labels |

The ignored `artifacts/codetrace-1.0.0/` directory contains both Python wheels/source distributions, the client-only VSIX, exact runtime constraints, MIT/third-party notices, INSTALL.md, release.json and SHA256SUMS. The build copies installed React-family license texts into served assets. Source archives are reproducibly buildable from the documented inputs; byte-identical ZIP/tar output across timestamps/tool versions is not promised. Checksums are integrity metadata, not code signing or notarization.

```sh
sh scripts/build-release.sh NEW_DIRECTORY
backend/.venv/bin/python scripts/verify-release.py NEW_DIRECTORY
```

The builder refuses existing destinations and publishes nothing. Runtime installation uses **both local project wheels** and the supplied constraints in a new Python environment. Node.js/uv are development tools, not required by an installed backend wheel. A model/runtime/editor is not bundled. See [installation, upgrade, rollback and removal](install-bundle.md).

## Validation evidence

Local target: **Apple Silicon macOS, Python 3.13.7, Node.js 22.18.0, VS Code 1.148.0**, cached Chromium. CI is configured for macOS Intel/Python 3.11 and 3.13; this record does not claim a fresh hosted run or local execution under 3.11. Windows/remote/virtual workspaces are unsupported; other POSIX targets and compatible editors are not individually release-validated.

| Check | Observed result |
| --- | --- |
| Backend | 281 tests passed (94.708 seconds), including auth/Origin/CSRF, boundaries, migration/backup, durable jobs, cancellation/restart, evaluations and comparisons. |
| Git reader | 22 tests passed, including two added existing-commit cases for distinct staged/unstaged inputs and rename/deletion. Disposable clones import existing history; no new commit is made. |
| Dashboard | 65 unit/component tests passed; generated API check and production TypeScript/Vite build passed. |
| Browser | 15 Chromium workflows passed (51.6 seconds), including current review/history/index/labels/evaluation/comparison behavior. |
| Accessibility | Selected WCAG 2 A/AA, 2.1 AA and 2.2 AA axe rules reported zero violations in tested connection/change/review/index/provenance/evaluation/comparison light/dark states. Skip-link/focus/table keyboard and 390px no-page-overflow checks passed. This is not a comprehensive audit or screen-reader certification. |
| Extension | 35 unit/HTTP tests and one actual-backend SDK integration passed. Packaged 1.0.0 VSIX ran in an isolated native host with shared dashboard/API IDs, evidence, model fixture/index/labels, restart and light/dark checks. |
| Fresh install | Installed both wheels plus exact third-party dependencies into a new environment outside the checkout. Verified own installed imports, --version/health, served dashboard/notices, PY001, index/label, two 24-case runs, private comparison export, 0700/0600 state and restart/stop. Initial offline install disclosed a missing cached wheel; registry install fetched only pinned pydantic-core, then the complete check passed offline. |
| Upgrade | Committed 0.17.0 created disposable schema-9 data; installed 1.0.0 preserved original repository/review/finding/index/label/evaluation rows and token. Replay, version disclosure, comparison/no-overwrite, restart, deletion and stopped-service backup passed. Existing migration tests cover older schemas and private pre-upgrade backups. |
| Documentation | 61 Markdown files/links/fences, 42 JSON examples, all 58 operations and 28 Mermaid diagrams checked; desktop/light/dark/mobile synthetic screenshots inspected. |
| Runtime npm advisories | Dashboard and extension runtime dependency audits reported zero advisories on the validation date; this does not establish independent security certification. |
| Artifacts | Both wheel/sdist MIT copies, final built dashboard/license bytes, synthetic corpus, client-only VSIX allowlist, manifest hashes and unchanged source/project Git index checked. Existing-destination refusal preserved every artifact; a modified-bundle negative check was rejected. No repository code is executed. |

Use `sh scripts/check-project.sh --browser` for common verification and `npm --prefix extension run test:vertical` for the separate native host. Generated assets, test output, runtime state and release artifacts remain ignored. The owner can follow the [demo](demo.md) before choosing a commit/release.

## Product limits and handoff

PY001 is one heuristic. Model suggestions require review. The unchanged corpus hash is `f854fde8d42d3674bb19ef6e9232f24d3db6848e71e1d5800726b6b78de802ca`: 16 development / 8 public designated held-out cases. The deterministic exact proxy retains 8 matches, 1 false positive and 7 misses, plus one unscored ambiguous warning. Labels are implementation-authored drafts, not independently adjudicated accuracy. No new real-model benchmark or provenance-quality measurement was run.

No real agent session/hook, global Ollama/model change, model download or project-local runtime was introduced. Finding text may quote source; private state/backups/exports/open documents have separate lifetimes. The service is for one trusted desktop user. See [privacy](privacy.md) and [third-party notices](THIRD_PARTY_NOTICES.md).

The local MVP is ready for owner testing and stage-by-stage Git review. Publishing source, tags, GitHub Releases, Marketplace or package-registry artifacts is an owner choice and remains undone. Future work includes independently reviewed datasets, broader rule/language coverage and separately validated opt-in agent capture; these are not hidden completion claims.
