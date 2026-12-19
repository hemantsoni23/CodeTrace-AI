# Current status

**The 1.0.0 local MVP is complete through Stage 9A–9B.** Backend/dashboard/extension 1.0.0 share API 1/schema 9; engine remains 0.1.0. Reviews, optional local-model controls, metadata/search/context, self-report labels, history/comparisons, persistent evaluations and human judgments are implemented. Automatic live agent capture remains unsupported; optional 7B.2 live validation is separately pending explicit configuration authorization.

## Checkpoint 9 — local release readiness

Verified locally on **19 December 2026**: **281 backend, 22 engine, 65 dashboard unit, 35 extension unit, one actual SDK integration and 15 Chromium workflows passed**. Production build/contract and lint/format checks passed. Added system/light/dark themes, skip-link/main focus, keyboard comparison tables, responsive/accessibility checks, and ended failed evaluation loading states. The selected automated WCAG rules reported zero violations; no comprehensive accessibility certification is claimed.

Packaged native VSIX light/dark/shared-client checks passed in an isolated editor. Fresh wheel installation outside the checkout and committed 0.17.0-to-installed-1.0.0/schema-9 upgrade passed with preserved original rows/token, replay/comparison/export/restart/deletion/backup. Both Python wheel/sdist MIT copies, bundled browser notices, client-only VSIX and manifest checksums were checked. Two added committed-history tests import existing history into disposable clones without new commits. A release build/verifier, installation/removal notes, concise README/Mermaid diagrams, synthetic screenshots/demo, onboarding and honest portfolio guidance complete the handoff.

See the [release record](release.md) for actual scope/platform/check details and the [demo](demo.md) for owner testing. No global runtime/model/agent/hook change, real-model benchmark, hosted CI result, staging, commit, tag, push or publication is claimed. The draft-labelled corpus/hash and deterministic outcomes remain unchanged. Final release build/verification, packaged native host and offline fresh/upgrade checks also passed after the final package/documentation updates. Documentation checks covered 61 Markdown files, 42 JSON examples, all 58 operations and 28 parsed Mermaid diagrams. Runtime npm advisory checks reported zero advisories. The records below are historical checkpoints, not current version instructions.

## Checkpoint 8B

Backend **0.17.0/API 1/schema 9**, dashboard **0.11.0**, extension **0.9.0**. **58 operations/46 paths**. Same-case retained evaluation comparisons now work through authenticated GET, CLI/private export and the dashboard. Baseline/candidate pins survive history browsing; configuration/environment/context/coverage differences and original judgment revisions remain visible. Compact per-case rows and view filters preserve full denominators. No inference rerun, source read, comparison persistence, migration or dependency is added.

The service reads both reports/current judgments in one SQLite snapshot and rejects different pinned manifests/selections/available hashes/limits, duplicate finding identities, inconsistent finding/case hashes, and forged exact-score cardinalities/anchors. Partial terminal reports expose structural metrics while quality is withheld. Quality deltas require completed results and the same method; proxy/human methods remain distinct, pending/uncertain/cleared decisions stay unavailable, and undefined denominators remain null. CLI preserves explicitly allowlisted evaluation error codes with safe generic messages. Review polling unit coverage now uses a controlled clock rather than a short real-time polling window.

Verified locally on **19 December 2026**:

| Check | Result |
| --- | --- |
| Backend regression | **281 tests passed** in 92.821 seconds, including **15 new comparison API/CLI tests** covering direction/null rates, same-case/request-split behavior, model judgments/mixed methods, ambiguity, partial reports, input/version/snapshot mismatch, forged/duplicate evidence, auth/Origin, response bounds, concurrent deletion/decision edits, restart and private export/deletion. |
| Dashboard | **62 unit tests passed**; production TypeScript/Vite build passed. **14 Chromium flows passed** in 41.0 seconds, including comparison pins, history filters, same-method vs mixed-method limits, explicit refresh after external judgments, export, source-independent opening, deletion, keyboard focus and 390px layout. Desktop/mobile screenshots inspected; no page overflow. The comparison flow also passed independently (2.4 seconds) with a dedicated empty-answer model fixture, so it does not depend on prior model tests. |
| Existing compatibility | **35 extension unit tests**, **1 actual-backend SDK integration** against 0.17.0, and **20 engine tests passed**. No new native evaluation UI or fresh native-host installation is claimed. |
| Contracts/format | Shared TypeScript contract regenerated/checked. Exact workflow Ruff lint/format targets passed (**90 Python files formatted**); diff check passed. Locked offline sync changed only the backend project version; dashboard lock changes only its root package version. |
| Packaged/manual flow | Built wheel/sdist offline; loaded the wheel's own code outside the checkout. Comparison module/corpus/MIT/built-dashboard bytes checked. Actual documented all-case CLI submissions/waits/comparison/export, no-overwrite, restart and deletion passed; project source/index remained unchanged. Final wheel assets match the final dashboard build. |
| Upgrade preservation | A completed 0.16.0 all-case evaluation from the committed code was read/compared by packaged 0.17.0 using the same schema-9 state. Original raw report JSON, request/key hashes and token were unchanged; same-key replay worked; no migration/backup was added. Old/new backend/environment differences were disclosed. |
| Bounded scale sample | Prepared repeated metadata for two **100-case** reports, ten comparison read/validate/encode samples: **117,278-byte** JSON, **58.71 ms median / 61.48 ms maximum**, **4,073,261 bytes** of traced Python peak allocations. This is a local serialization/read-bound check, not real-model/source-analysis throughput, total process memory, diverse labelled accuracy or statistical significance. |
| Documentation | README/API/setup/architecture/database/privacy/evaluation/stages/status and new 8B guide/decision 0018 updated. **52 Markdown files, 42 JSON examples, all 58 operations and 42 Mermaid diagrams** validated. |

No real installed-model benchmark or global runtime/agent/hook change, model download, hosted workflow trigger, staging, commit or push. No project-local runtime recreated. Draft labels/public held-out limits, unevaluated provenance and unvalidated real capture remain explicit. The original 24-case corpus/hash and deterministic baseline (8 matches/1 false positive/7 misses plus one unscored ambiguous warning) are unchanged. See the [8B walkthrough](stage-8b.md). **Stop for owner testing/push before Stage 9 release readiness.**

## Workflow repair: run 49140160173

Read-only authenticated job logs confirm [run 49140160173](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/49140160173) used owner-pushed **8173a39**. Dashboard unit tests passed 54/55; the cancel/retry test could not find the Retry button within Testing Library's default asynchronous lookup window during the cancel-response/status refresh. Backend 3.13 failed Ruff formatting because the new synthetic evaluation answer list in `dashboard/test/server.py` needed multiline formatting. Backend 3.11 was cancelled during setup by matrix fail-fast; it did not report a test failure. Extension and both engine jobs passed. Dashboard browser tests were not reached.

Formatted the fixture with the installed Ruff formatter. The cancel/retry unit test now controls the pending cancellation response, checks Retry is absent before completion, resolves cancellation and flushes React state with `act`, then checks the original cancellation request and retry/new-run callback. Queries are scoped to Review detail. No application behavior, global timeout, workflow configuration, dependency or API/schema changed. README lint/format commands now match the workflow's complete target list, including scripts and the dashboard fixture; the earlier backend-only commands missed that file.

Local verification on **13 December 2026**: focused ReviewWorkspace **12/12 passed**; full dashboard **55/55 passed on three consecutive CI-mode runs**; the exact workflow Ruff lint and formatting commands passed (**88 files formatted**); generated contract check and production TypeScript/Vite build passed. This patch changes only tests/fixture formatting and documentation, so prior Stage 8A.3 backend/browser/native validation is recorded separately below. No hosted rerun was triggered or successful hosted result claimed. No files were staged, committed or pushed.

## Checkpoint 8A.3

Backend **0.16.0/API 1/schema 9**, dashboard **0.10.0**, extension **0.9.0**. **57 HTTP operations/45 paths**. The global dashboard evaluation workspace runs without a registration: catalog/split/case selection, explicit provider/readiness/context controls, queue progress, paged/filtered history, pinned run/case selection, reports, source inspection, cancel/retry, export and confirmed deletion. Persistent CLI submission accepts local-model/context options and repeatable bundled `--case` selection; offline deterministic commands remain unchanged.

Model runs use the production provider/output/context services. Related mode builds a disposable production index over only the case's tracked synthetic files. Reports retain actual observed model/digest/runtime/context/counters and stop later cases on observed identity drift. Automatic model quality counts/rates remain null. Separate per-case human decisions require every original finding once, one match per expected issue, explicit zero-finding confirmation and no remaining uncertainty before aggregate quality metrics appear. Original reports remain immutable. Schema 9 adds revision-checked current judgments/clear tombstones with evaluation deletion cascade and a private pre-upgrade backup. Source inspection refuses a changed bundle/hash or mismatched pinned labels.

Verified locally on **13 December 2026**:

| Check | Result |
| --- | --- |
| Backend | **266 tests passed** in 95.623 seconds, including **14 new model/subset/judgment tests**. Actual synthetic HTTP provider/context/index, no automatic quality credit, pending/uncertain/empty/duplicate decisions, issue assignment, stale/concurrent revisions, clear/deletion, invalid output, running cancellation, total deadline, identity drift, evidence pin/auth/CSRF, schema-8 backup and old-key/restart behavior exercised. |
| Dashboard | **55 unit tests passed**; **13 Chromium browser flows passed** in 41.1 seconds. Added deterministic and explicit synthetic-model evaluation flows, export, history pins, source/judgments/clear and responsive checks. Existing review/index/provenance/comparison flows remain green. Desktop/390px screenshots inspected; no horizontal overflow. Selected case stays pinned after a judgment save. |
| Existing clients/reader | **35 extension unit tests**, **1 actual-backend SDK integration** against 0.16.0, and **20 engine tests passed**. No new native evaluation UI or fresh native-host installation test is claimed. |
| Build/contracts | Production TypeScript/Vite build, extension compile, generated contract check, Ruff and diff checks passed. Offline locked sync changed only the backend project version; no dependency added. |
| Built artifact walkthrough | Wheel/sdist built offline. Extracted wheel loaded its own code outside the checkout; new modules/corpus/MIT bytes checked. Actual CLI all-case deterministic baseline and synthetic-model related single-case run, 0600 new-file export, explicit source read, human judgment, restart/persistence/deletion and unchanged project Git index passed. |
| Real upgrade | Actual packaged 0.15.0 completed evaluation upgraded from schema 8 to packaged 0.16.0/schema 9 in a disposable directory. Original raw report JSON, request/key hashes and token stayed unchanged; same-key replay and historical metrics remained readable; private v8 backup checked. |
| Documentation | README/API/setup/architecture/Mermaid/database/privacy/evaluation/stages, this status, the new walkthrough and decision 0017 updated. **50 Markdown files, 42 JSON examples, all 57 operations and 39 Mermaid diagrams** checked. |

An existing retention browser test exposed an asynchronous assertion race: it read the count immediately after clicking prune confirmation and saw the prior 20 rows. It now waits for the confirmation dialog to close after the mutation completes, then checks one retained row. No product retention behavior, workflow runner or timeout changed. New evaluation tests use role-based exact select locators. An initial duplicate-finding fixture was deduplicated by the production validator; using distinct suggestion titles now exercises the intended double-credit rejection.

All model runs in these checks used disposable synthetic loopback fixtures. No real Qwen benchmark, model-quality/independent-label claim, global Ollama/agent change, model download, active hook, hosted workflow run, commit or push. Project-local runtime remains absent. The corpus/hash and all-case deterministic outcome remain unchanged: 24 completed, 8 TP/1 FP/7 FN plus one unscored ambiguous warning, against draft labels. See the [8A.3 walkthrough](stage-8a-3.md). **Stop for owner testing/push before 8B evaluation comparison/hardening.**

## Checkpoint 8A.2

Backend **0.15.0/API 1/schema 8**, dashboard/extension **0.9.0**. **Eight new operations** bring the API to **54 operations/43 paths**. Named bundled datasets can now be enqueued through the authenticated service, with source-free pinned manifests, options/evaluator/policy identity, progress, saved reports, filtering/paging, idempotency, cancellation, retry and terminal deletion. Offline dataset/run CLI behavior is preserved. No custom corpus import, model execution, new dependency, registered repository or agent hook is required.

Evaluation jobs share one transactional FIFO and capacity with reviews/indexes. Queued work survives restart; previously running work becomes interrupted or previously requested cancellation becomes cancelled. The worker verifies pinned inputs before execution. Timeouts/case failures can retain partial reports and full known-issue denominators; invalid/oversized/fatal output has no retained result. Durable cancellation wins over a late completed commit. Reports and manifests are independent of review retention/registration cascades, and explicit terminal deletion collects unreferenced manifests. Schema-7 upgrade creates a private backup and preserves existing data.

Verified locally on **13 December 2026**:

| Check | Result |
| --- | --- |
| Backend regression | **252 passed**, including **22 new persistence/API/lifecycle/CLI tests** alongside the existing 230. Covers source-free catalog, pinning/unsupported inputs, concurrent idempotent replay, filtering/pages, queue/capacity across three job families, progress, cancellation and late-commit precedence, partial errors/deadlines, report bounds/corrupt or forged results, retries/deletion/manifest collection, graceful shutdown/restart and real service CLI. |
| Migration preservation | Actual schema-7 state upgraded to 8 with a private v7 backup. Existing review/result/key/feedback, index, source label and retention settings preserved; earlier migration regressions also passed against schema 8. |
| Shared client compatibility | **49 dashboard component/unit tests, 35 extension unit/HTTP tests and 1 actual editor SDK integration passed** against the regenerated contract/backend. SDK covers existing review/comparison/restart/deletion/feedback/labels/evidence. No new dashboard/native evaluation UI is claimed. |
| Chromium workflows | **11 passed** against the completed 0.15.0 backend. The comparison navigation repair also passed three focused repetitions and all eleven flows before evaluation changes. Existing scopes/model-fixture/history/index/context/provenance flows retained. |
| Documented service demo | Actual catalog/start/wait/list/show/private export/no overwrite/idempotent replay/restart/confirmed deletion and exact guide report-reader snippet passed using disposable service state. Source and project Git index preserved. All-case result remains 24 completed, 8 matches/7 misses/1 false positive plus 1 unscored ambiguous warning against draft labels. |
| Packaging/setup/contracts | Locked offline sync changed only backend version metadata; no dependency change. Offline wheel/sdist includes new implementation, corpus and matching root MIT. Packaged remote and offline CLI worked outside the checkout. API contract check, dashboard production TypeScript/Vite build and extension compile passed. |
| Lint/documentation | Ruff check/format (**85 files**) and whitespace checks passed. **48 Markdown files/links/fences, 40 JSON examples, all 54 API operations and 36 Mermaid diagrams checked.** README/API/setup/architecture/database/privacy/evaluation/stages, [8A.2 guide](stage-8a-2.md) and [decision 0016](decisions/0016-persistent-evaluations.md) updated. |

The 24-case corpus/labels/scoring semantics are unchanged from 8A.1. Labels remain implementation-authored drafts and the public designated holdout is not an independent blind benchmark. Model/context comparisons and provenance evaluation remain unevaluated. No user runtime/model/agent configuration was changed. No new hosted CI result is claimed until the owner pushes; no project staging/commit/push occurred. Stop for owner testing/push before **8A.3: dashboard evaluation controls and explicitly configured model evaluation/judgment**.

## Workflow repair: run 47139016247

Read-only authenticated Actions/job logs confirm [run 47139016247](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/47139016247) used owner-pushed f8b38ec. Backend/engine Python 3.11/3.13 and extension jobs passed; only the dashboard browser job failed, with 10/11 scenarios passing. Startup was healthy at 37.08 seconds. The failure at workspace.spec.ts:139 expected zero filtered findings but saw one after reopening the baseline review.

The test previously accepted any visible one-finding view, which could belong to the prior candidate while hash navigation/reloading the baseline was still in progress. It now waits for the requested baseline UUID in Review detail and aria-busy=false, then scopes the finding filter to that detail. Product filtering and workflow settings are unchanged. The existing failed-browser trace/context upload worked. Locally the corrected scenario passed three repetitions (12.7 seconds), the full pre-stage suite passed eleven flows (34.7 seconds), and all eleven passed again against backend 0.15.0 (35.2 seconds). Local missing headless Chromium was restored as a test prerequisite. No hosted rerun was triggered.

## Checkpoint 8A.1

Backend **0.14.0/API 1/schema 7**, dashboard/extension **0.9.0**; **46 HTTP operations/37 paths** unchanged. The new offline evaluation package includes a strict versioned **24-case** synthetic corpus, fixed **16 development / 8 designated held-out** split, draft labels/rationales/expected anchors, shared reader/PY001 runner, exact scoring and `evaluations datasets|dataset|run` CLI. It dispatches before service discovery and needs no running backend, registration, token or model. Fresh private temporary Git indexes/worktrees are removed per case; existing repositories are not used as fixture workspaces.

The matching policy is exact_rule_anchor_v1: one exact rule/version/path/after-range match per issue, duplicate/partial predictions receive no extra credit, ambiguous cases stay unscored, undefined rates are null and skipped/unfinished known issues remain misses. Reports retain completion/failures/skips/no-checks separately and mark provenance unevaluated. Optional 0600 JSON export is bounded to 4 MiB and refuses existing destinations/final symlinks. No source/diff/prompt/private temporary root or credential is exported. No service database/route/migration/dependency or global runtime/agent change.

Verified locally on **3 December 2026**:

| Check | Result |
| --- | --- |
| Backend regression | **230 tests passed**, including **22 new evaluation tests** covering strict datasets/paths/anchors/resources, draft/split metadata, duplicate/partial/invalid/generic-rule scoring, null denominators, retained misses, cooperative cancellation/deadline, safe case/cleanup failures, actual full-corpus Git/rule behavior, cleanup and private export/CLI independence. |
| Offline corpus sample | **24/24 completed**, 0 execution failures; **8 exact matches, 7 misses, 1 false positive**, plus 1 unscored ambiguous warning. 15 known issues, 7 clean cases, 3 ambiguous cases; 10/10 returned locations valid; 8 skipped files/no-checks cases. These are draft-label proxy outcomes, not independently judged accuracy or model-quality claims. |
| Actual reader boundaries | Socket creation blocked during full-corpus runner test. Instruction-like/raising fixture source was not executed. Actual index/worktree rename metadata, deletion, binary/invalid syntax, filename spaces, no newline and limited source context exercised. No committed-history/staged-review benchmark claim. |
| Existing client compatibility | **1 actual editor SDK integration passed** against backend 0.14.0, including saved comparison/restart/deletion/labels/feedback/evidence. Shared API contract check passed; clients/routes/schema unchanged. No new browser/native UI is claimed. |
| Setup/package | Locked offline sync reused existing dependencies; only backend package version changed. Backend wheel/sdist built offline with bundled corpus and MIT. Actual wheel extracted outside the checkout loaded its own package and reproduced dataset hash/outcome counts. |
| Documented walkthrough | Actual installed CLI listing/inspection/all-case run and exact guide report-reader snippet passed without service state/token, with private export and no-overwrite refusal. Project Git index hash and working-tree status preserved. |
| Lint/documentation | Ruff check/format and whitespace checks passed. README/API/setup/architecture/privacy/database/stages, extension compatibility context, [evaluation protocol](evaluation.md), [8A.1 guide](stage-8a-1.md) and [decision 0015](decisions/0015-evaluation-foundation.md) updated. Documentation validation covers **46 Markdown files/links/fences, 38 JSON examples and all 46 API operations**; all **34 Mermaid diagrams parsed**. |

The corpus is implementation-authored with AI-assisted draft labels, including a contextual clean judgment, and has not received independent owner/reviewer adjudication. Its designated held-out split is public and exercised by tests, not a blind independent benchmark. A report's execution success does not mean full check coverage or issue recall. Timings include fixture/Git/analysis/cleanup; hardware/runtime versions are in each report. Provenance and model/context-mode comparisons remain unevaluated.

Earlier owner-pushed CI runs for commits 42d04d6 and 3789f1d were confirmed successful during the previous workflow investigation; this new 8A.1 work has no hosted result until the owner pushes it. No project staging/commit/push occurred. Stop for owner testing/push before **8A.2: persistent evaluation datasets/jobs/runs and authenticated API lifecycle**. Dashboard/model controls follow in 8A.3; live Codex capture remains independently disabled/pending explicit opt-in.

## Checkpoint 7C.2

Backend **0.13.0/API 1/schema 7**, dashboard/extension **0.9.0**. Both clients consume the existing comparison GET; the API remains **46 operations/37 paths**. No backend route, migration, dependency or global model/agent configuration changes. Explicit baseline/candidate pins survive history paging/filtering. Reports expose original scope/hash/configuration/coverage, full counts, candidate groups and matching limits. Severity/category/rule/literal-path and comparison-status filters affect display only, retaining whole groups and unchanged complete totals.

Comparison reads are cancellable; identity/reference/count validation and obsolete-response guards prevent a late or mismatched report from replacing the current selection. Explicit history refresh/local history mutations invalidate reports. IDs remain except for native confirmed history deletion, which resets selected-review and comparison state. External changes require another read. Evidence actions first reload retained history, then check original scope/hash/all untracked paths and finding membership/location before showing read-only source. Stale evidence is refused while historical results remain; deleted-run errors clear reports. Open editor documents remain independent historical copies.

Verified locally on **2 December 2026**:

| Check | Result |
| --- | --- |
| Dashboard unit/components | **49 passed**, including pinned selection, escaped metadata, unchanged filter totals, original evidence requests, stale/deleted handling, ID/count/reference validation, cancellation and obsolete responses. |
| Extension unit/navigation | **35 passed**, including comparison contract validation, complete-group filter behavior, plain-text reports and authenticated cancellable GET/error handling. |
| Actual backend/editor SDK | **1 integration test passed**, including persisted comparison after restart, original unknown attribution despite self-report labels, deleted-run refusal and existing source/feedback parity. |
| Chromium workflows | **11 passed** in CI mode against the real disposable backend. Comparison flow covers stable pins/history filters, full totals, guarded evidence, refresh/deletion, single-review path filters and no extra jobs/source edits. Final desktop and 390px screenshots inspected. An existing broad LLM001 text locator was scoped to the finding to exclude the new rule option. |
| Installed native package | **0.9.0 VSIX passed** in isolated VS Code 1.148.0: Chromium → service restart → native finding/feedback parity, comparison/filter commands and document updates, checked/stale evidence, externally deleted-run refresh, existing fixture-model/indexed-source/context/label checks. Source/index preserved; backend survives editor exit. Picker clicks and cancellation timing are not fully automated. |
| Contracts/build/package | Shared API contract, production TypeScript/Vite build and extension compile passed. VSIX has **17 client-only files**, root MIT license, current README and compiled comparison code; no engine/tests/credentials. Client locks change only package versions. |
| Model-free demo | Actual documented create-demo/CLI flow passed: PY001 quantities.py:4–5, repeated-run persisting candidate, exact handler edit yielding resolved/reversed-added candidates and disclosed snapshot differences; comparisons preserve source/Git. No model or hook call. |
| Documentation | **43 Markdown files/links/fences, 38 JSON examples, all 46 API operations and 32 Mermaid diagrams checked.** README/API/setup/architecture/privacy/database/stages, extension README, [7C.2 guide](stage-7c-2.md) and [decision 0014](decisions/0014-comparison-client-state.md) updated. |

Backend code is unchanged; its **208-test** comparison regression result is recorded under 7C.1, not a new run for this client checkpoint. No hosted CI or new real-model accuracy claim. The earlier macOS runner and bulk-history completion repairs remain intact. Stage 7C is complete; Stage 7's real-capture branch is still pending. Stop for owner testing/push before 8A. No project staging/commit/push occurred.

## Checkpoint 7C.1

Backend **0.13.0/API 1/schema 7**, dashboard/extension **0.8.0**. One new authenticated read operation brings the API to **46 operations/37 paths**. `codetrace-server jobs compare BASELINE_UUID CANDIDATE_UUID` uses that API. Two distinct completed runs from the same repository registration are loaded in one database read transaction, including their bounded findings. There is no migration, dependency change, comparison persistence, source/Git/label read or model call.

The report contains both original runs, exact candidate groups and saved input/reviewer/context differences. A separate versioned key avoids treating snapshot-bound finding fingerprints as cross-run identities. Exact rule/version/path/side/range/category/severity and normalized title match; moved/renamed/rewritten candidates do not. Duplicate keys remain ambiguous. Added/resolved/persisting are candidate-presence labels, not bug/fix/semantic-equivalence verdicts. Group counts, original finding totals, coverage/skips and historical freshness remain distinct; there are no quality, accuracy or authorship scores.

Verified locally on **1 December 2026**:

| Check | Result |
| --- | --- |
| Backend regression suite | **208 passed**, including **12 new comparison tests**: snapshot-independent matching, normalized title/prose changes, exact identity differences, duplicates, empty/skipped/stale/configuration disclosures; actual API immutability/auth/Origin/validation; successful-run and same-registration guards; unavailable source; corrupted/oversized/mismatched results and bounded responses; coherent history-deletion race; actual CLI/restart/deletion behavior. |
| Existing client compatibility | **1 editor SDK integration test passed** against backend 0.13.0. Production dashboard TypeScript/Vite build and extension compile passed against the regenerated shared contract. No new browser/native comparison UI is claimed. |
| Setup/contracts/lint | Offline lock/sync used cached dependencies; only backend version changed. Shared contract, Ruff check/format and whitespace checks passed. No VSIX version/package change was needed for this API/CLI checkpoint. |
| Documented demo | create-demo --review produced PY001 quantities.py:4–5; repeated runs yielded one persisting candidate. The exact guide edit removed that warning; comparison yielded one resolved/reversed-added candidate and disclosed snapshot differences. Comparisons preserved all source/Git files and made no model/hook call. |
| Documentation | **41 Markdown files/links/fences, 38 JSON examples, all 46 API operations and 31 Mermaid diagrams checked.** README/API/setup/architecture/database/privacy/stages, [walkthrough](stage-7c-1.md) and [decision](decisions/0013-historical-candidate-comparison.md) updated. |
| Scope | Existing history filters remain available. Comparison controls and finding filters in dashboard/native clients are 7C.2; real Codex capture still needs explicit opt-in and no hook was enabled. No new real-model evaluation or hosted CI claim. |

Use the [7C.1 walkthrough](stage-7c-1.md) for model-free testing. Stop for owner testing/push before 7C.2. The pending 7B.2 activation question was not interpreted as authorization by the general request to move stages. No project staging/commit/push occurred.

## Checkpoint 7B.2 preparation

Backend **0.12.0/API 1/schema 7**, dashboard/extension **0.8.0**. The new standalone `codetrace-codex-lab` entry point has no backend connection, HTTP route, migration or new dependency. The API remains **45 operations/36 paths**. Preparation creates a new private temporary workspace outside existing Git workspaces, one synthetic sample.py, private metadata/SQLite and an inactive, reviewable pre/post hook proposal. Active configuration is not installed.

The collector validates the exact workspace and narrow pre/post metadata, samples only the fixed watched file and stores hashes/correlation/tool/time/optional supplied model/response-presence metadata. It never executes the supplied command or reads transcripts. Source bytes and raw command/output/JSON/IDs are discarded. One hundred observations, 64 KiB input/file bounds, no-follow/single-link/identity checks and transactional SQLite bound the experiment. Missing/reordered/duplicate/overlapping hooks and tool/model disagreement are incomplete/ambiguous. Reports always keep attribution unknown and capture unverified/unsupported.

Verified locally on **1 December 2026**:

| Check | Result |
| --- | --- |
| Backend regression suite | **196 passed**, including **12 lab tests** for inactive/private/quoted proposals; hash-only retention; no execution; invalid/oversized/wrong-root input; shell/MCP metadata; missing/reordered/duplicate/overlapping callbacks; tool/model disagreement; source-read races; missing/symlink/hardlink/FIFO/oversized/non-UTF-8 files; replaced/unsafe state; capacity; concurrent processes; actual quiet collector/report CLI. |
| Final focused lab suite | **12 passed** again after hardening corrupt-manifest handling. |
| Environment | Initial restricted regression run could not bind 29 disposable test sockets. The same complete suite passed with loopback permissions; no user service or global model was used. |
| Setup/contracts/lint | Offline lock/sync updated the backend and installed its CLI using cached dependencies; dependency versions unchanged. Shared API contract and Ruff check/format passed. |
| Documentation and demo | **39 Markdown files/links/fences, 37 JSON examples, all 45 HTTP operations and 28 Mermaid diagrams checked.** The installed-CLI walkthrough passed inactive prepare → exact guide-generated pre/post inputs → quiet collection → unknown/unchanged report, preserving source and creating no active hook. README/API/setup/architecture/privacy/database/stages, [guide](stage-7b-2.md) and [decision](decisions/0012-isolated-codex-validation-lab.md) updated. |
| Existing clients | **1 actual editor SDK integration test passed** against backend 0.12.0. Client code/package versions unchanged. This preparation adds no client UI or HTTP operation; previous checkpoint browser/native evidence remains historical, rather than a new live-capture result. |
| Live gate | A fresh reviewable lab was prepared with zero observations and no active .codex/hooks.json. Actual activation, ordinary Codex hook trust and a small synthetic real-agent session await explicit approval. No production capture or recorded attribution is claimed. |

**7B.2 is not complete.** The specification requires showing the configuration/recording method before enabling an adapter. Review the [7B.2 proposal](stage-7b-2.md) before authorizing the isolated experiment. No project staging/commit/push occurred.

## Checkpoint 7B.1

Backend **0.11.0/API 1/schema 7**, dashboard/extension **0.8.0**. Two new operations bring the API to **45 operations across 36 paths**. There is no migration or new dependency. The authenticated capability report records a dated investigation of official Codex documentation and local CLI **0.171.0-alpha.13.2** protocol schemas. This is a static assessment, not runtime detection or an observed agent session.

The dashboard and CLI inspect explicitly supplied pre/post examples. Only bounded canonical `apply_patch` header hints are recognized; shell/editor/MCP writes are not inferred. Exact registered-root checks, independent supplied model metadata, hashed correlation identifiers and unknown/unverified output keep the distinction visible. The inspector reads no candidate source, executes no command, contacts no agent/model and persists no example/event/label/job/capture setting. The native **Inspect Provenance Adapter Support** command opens the same read-only assessment. Existing self-report labels and original review findings remain separate.

Verified locally on **1 December 2026**:

| Check | Result |
| --- | --- |
| Backend suite | **184 passed**. New inspector/API/real-CLI checks cover correlation without raw identity retention, bounded/unsafe/unsupported hints, absent model, invalid Unicode, no execution/source reads/persistence, workspace replacement, auth/CSRF and payload limits. |
| Shared Git reader | **20 passed**. |
| Dashboard unit/component | **41 passed**, including explicit synthetic inspection, cleared raw input, malformed/oversized refusal, escaped model metadata and cancellation of obsolete results. |
| Chromium workflows | **10 passed** in CI mode against a disposable actual backend. New assessment flow covers synthetic/unsupported tools, unknown/unverified results, no new jobs/labels and unchanged source. Desktop and 390px screenshots inspected. |
| Extension unit/navigation | **30 passed**, including rejection of forged enabled/supported/runtime-detected capability data. |
| Actual backend/editor SDK | **1 integration test passed**, including the disabled assessment alongside existing identity, label, feedback, evidence and restart checks. |
| Installed native package | **0.8.0 VSIX passed** in isolated VS Code 1.148.0. New adapter command/document checked; existing Chromium → restart → native shared finding/feedback, synthetic model reader, checked source/context and label checks retained. Source/index preserved; backend survives editor exit. No real agent or model turn was run. |
| Setup/contracts/package/lint | Offline locked backend upgrade reused cached dependencies. Generated contract, production dashboard build, editor compile, Ruff check/format and diff checks passed. MIT/client-only VSIX contains **16 files**, without engine/tests/credentials. |
| Documented demo | `create-demo --review`, registration, disabled assessment, file/stdin inspection parity and wrong-root refusal passed. Expected orders.py hint stayed unknown/unverified, with no events/labels/jobs and unchanged source/Git files. |
| Documentation | **37 Markdown files/links/fences, 36 JSON examples, all 45 API operations and 26 Mermaid diagrams checked.** README/API/setup/architecture/privacy/database/stages, investigation report, decision and 7B.1 walkthrough updated. |
| Scope | No hook/configuration installation, transcript discovery, app-server attachment, Git-note change, global Ollama change, real-capture validation, model-quality claim or hosted CI result. |

Use the [7B.1 walkthrough](stage-7b-1.md) for a model-free demo and the [capability investigation](codex-capability-investigation.md) for evidence and gaps. Generated schema presence and supplied JSON do not prove event origin, successful edits or authorship. Stop here for owner testing/push; **7B.2** first needs a concrete isolated collector/configuration proposal and explicit opt-in. No project staging/commit/push occurred.

## Checkpoint 7A

Backend **0.10.0/API 1/schema 7**, dashboard/extension **0.7.0**. Four new operations bring the API to **43**. Additive label/event tables preserve existing review/index data. Labels bind repository/scope/fingerprint/path/content hash, optional changed after-side range, selected untracked paths, ID and timestamp. Identical targets/kinds deduplicate. Full, partial, conflicting and mixed self-reports resolve conservatively; unknown never implies human or AI. Review findings and reviewer model identity stay separate from source labels.

Dashboard Provenance and native Show Source Labels / Label Saved Change / Remove Source Label expose current snapshots and paged historical metadata. Review findings inspect labels with their original scope/hash/all selected paths. Stale source is refused, while historical labels remain removable. Labels/events are independent of review retention and index clearing; registration removal cascades them. Storage caps are 500 labels and 500 internal fixture events/repository. No raw source/transcripts/prompts/raw session IDs/free-text notes are accepted as provenance payloads.

Verified locally on **1 December 2026**:

| Check | Result |
| --- | --- |
| Backend suite | **175 passed**. New exact/range/overlap/missing identity/hash/move/undo/staged/rename/bound fixture mappings; labels/dedup/conflict/partial/mixed/unknown; original findings independent; stale/restore/scopes/untracked; auth/CSRF/validation/privacy/capacity/paging/cascade; internal fixture event identity/rejection of real-adapter insertion; actual CLI show/label/list/stale/delete confirmation; real schema-6 backup and preservation of results/feedback/key/context/retention/index metadata. |
| Shared Git reader | **20 passed**. |
| Dashboard unit/component | **38 passed**, including captured scope/hash/range submission, confirmed/cancelled removal, stale refusal/no automatic retry, obsolete response cancellation, escaped fixture identities/no inferred model and pinned-review label requests. |
| Chromium workflows | **9 passed** against a disposable actual backend. New source-label flow verifies unknown defaults, dedup/persistence, conflicts/removal confirmation, review sidecar labels, cross-scope isolation, stale submission and saved metadata. Desktop/390px screenshots inspected; responsive form spacing and navigation verified. The affected mobile/keyboard and provenance flows passed again after visual fixes. |
| Extension unit/navigation | **29 passed**, including source-label metadata/target identity validation, rejection of forged recorded attribution and the new HTTP 201 success path. |
| Actual backend/editor SDK | Passed shared label IDs with browser, restart persistence, original review result stability, changed-snapshot refusal/unknown and historical deletion, alongside existing identity/feedback/evidence checks. |
| Installed native package | **0.7.0 VSIX passed** in isolated VS Code 1.148.0: Chromium → restart → native review/finding/feedback/model-fixture evidence, checked search/context and the new source-label document/ID/self-report metadata. Final source/index preserved; backend survives editor exit. Native label/removal picker clicking is not fully automated; direct source-label commands/readers and API/SDK writes were checked. |
| Setup/contracts/package/lint | Locked offline backend upgrade reused cached dependencies; no new dependency. Shared contract, production build, editor compile, Ruff check/format and diff checks passed. MIT/client-only VSIX contains **16 files**, including the new provenance reader, with no engine/tests/credentials. Dependency metadata was checked against resolved tarballs; a pre-existing xml2js lock-version mismatch was corrected to 0.5.0 without changing its resolved artifact. |
| Documented demo | The create-demo --review walkthrough passed unknown → AI self-report → conflict → removal; PY001 quantities.py:4–5/original attribution stayed unchanged; stale write refused, historical label reappeared only after exact fingerprint restoration; source/Git preserved. |
| Documentation | **34 Markdown files/links/fences, 33 JSON examples, all 43 API operations and 23 Mermaid diagrams checked.** README/API/setup/architecture/privacy/database/stages, 7A walkthrough and decision updated. |
| Scope | No global Ollama/model/agent configuration changes, new real-model quality claim or hosted CI result. Synthetic events remain fixtures and cannot establish recorded authorship. |

Use the [7A walkthrough](stage-7a.md) to test without a model. It explains self-report labels, exact snapshot/range binding, conflicts/gaps, stale input, review-side evidence, CLI/editor commands and deletion. A restored identical fingerprint can expose historical labels again; hash matching is content binding rather than a continuous edit history. No project staging/commit/push occurred. Stop here before 7B.

## Checkpoint 6B

Backend **0.9.0/API 1/schema 6**, dashboard/extension **0.6.0**. Three new operations bring the API to **39**. Schema 6 adds bounded AST identifier-frequency rows and nullable job-context configuration without rebuilding review tables. Legacy results, feedback, retention, generations and submission keys survive migration; default requests preserve old idempotency identities. Older indexes stay readable and request explicit refresh for current identifier metadata.

Filename, definition and identifier search returns ranked historical metadata with reasons/hashes. Source opening checks current generation, root, file policy and content hash, with bounded no-follow reads. Context modes are diff-only, snapshot AST and explicit related candidates. Offline preview uses the same selector as model jobs and creates no job/model call. Related files are currently tracked saved worktree candidates, even for staged reviews; enclosing AST uses the chosen snapshot. A shared input budget, probe/read/count/deadline limits and visible fallback keep retrieval bounded. Findings still require supplied changed after-side evidence. Context references/options/reasons/omissions are retained, while raw source/context/prompts remain transient. Model finding text can quote source.

Verified locally on **1 December 2026**:

| Check | Result |
| --- | --- |
| Backend suite | **162 passed**. New search/Unicode/paging/SQL/privacy cases; source generation/hash/range/byte/current-policy checks; snapshot AST without an index; related selection/fallback/budget/untracked boundaries; related-only finding rejection; offline preview auth/CSRF/deadline; model consumption and completion staleness; context cancellation/retry; real CLI search/source/preview/stale behavior; schema-5 backup/history/key/index preservation. |
| Shared Git reader | **20 passed**. |
| Dashboard unit/component | **33 passed**, including escaped checked source, stale clearing, submitted-query pagination, request cancellation, offline preview and invalidation after scope/budget changes. |
| Chromium workflows | **8 passed** against a disposable actual backend. New flow exercises two-file indexing/search, checked source/stale refusal, offline related preview, explicit synthetic-model submission, persisted context and checked related source. Desktop/390px screenshots inspected; viewport bounds passed. |
| Extension unit/navigation | **26 passed**, including indexed source identity/path/range/byte limits and context metadata/finding membership. |
| Native SDK integration | Passed actual backend/cookie/editor identity, fingerprint, feedback, restart and removal parity. |
| Installed native extension | **0.6.0 VSIX passed** in an isolated VS Code 1.148.0 profile: Chromium → restart → native shared review/finding/feedback, synthetic model evidence, indexed source/stale refusal, related-context result, unchanged final source/index and backend surviving editor exit. Native search/context prompt clicking was not automated; source commands/results were exercised in the actual host. |
| Setup/contracts/build/package/lint | Offline locked upgrade reused existing dependencies; no new dependency. Generated contracts, production dashboard build, editor compilation, Ruff check/format and whitespace checks passed. Final MIT/client-only VSIX contains 15 files and no engine, tests or credentials. |
| Documented demo | Two files/two symbols: first refresh parsed 2, second reused 2. All three preview modes produced expected effective modes; related candidate was helpers.py, PY001 was orders.py:6–7, previews created no jobs, source/Git preserved. |
| Documentation | **32 Markdown files/links/fences, 29 JSON examples, all 39 API operations and 20 Mermaid diagrams checked.** README, API, setup, architecture, database, privacy, stages, testing walkthrough and decision updated. |
| Model/CI scope | New model flows used explicit synthetic fixtures. No new real-model quality/latency or hosted CI claim. Global Ollama/model configuration and lifecycle were unchanged. |

Use the [6B walkthrough](stage-6b.md) to upgrade and test search/context without a model, then optionally select your separately installed local-only model. The [API reference](api.md) includes all three new addresses, request/query shapes, examples, response fields and safe errors. Context scores/links are heuristics, not resolved Python dependencies or relevance probabilities. Completion checks are historical observations; later edits require checking again. No project staging/commit/push occurred. Stop here for owner testing/push before 7A.

## Checkpoint 6A

Backend **0.8.0/API 1/schema 5**, dashboard **0.5.0**, compatible extension **0.5.0**. Eight index operations bring the API to **36**. Schema 5 creates index job/generation/file/symbol tables without rebuilding review tables; upgrade backs up previous databases and preserves existing results, feedback, retention and idempotency. Review and index jobs share one transactional FIFO worker and combined 100-pending/1000-total capacity.

Explicit refreshes index bounded tracked saved Python plus selected untracked paths. Content hashes and Python/extractor version avoid reparsing unchanged files. Functions, async functions, classes, lexical ranges/imports and syntactic call candidates are retained without full source, literals/docstrings/defaults or full ASTs. Candidate calls are not resolved dependencies. Skips, invalid syntax and truncation are disclosed. Rechecks precede atomic publication; failure/cancellation/interruption keeps the previous generation. Metadata is historical with freshness not checked, and no review/model context is retrieved from it yet.

Verified locally on **30 November 2026**:

| Check | Result |
| --- | --- |
| Backend suite | **148 passed**: prior regressions plus AST scope/decorator/lambda/comprehension/async extraction; incremental reuse/edit/delete/rename; explicit untracked/exclusions and non-UTF-8 Git metadata fixtures; file/total/metadata/deadline bounds; safe symlink-directory swaps; changed roots/inputs; idempotency/busy/cancel/retry; shared FIFO/capacity; shutdown/recovery; metadata privacy; schema-4 backup/model-history/feedback/key/retention preservation and actual CLI/restart/clear. |
| Shared Git reader | **20 passed**. |
| Dashboard unit/component | **29 passed**, including escaped metadata, generation identity checks, late-response abort, ambiguous-key reuse and retry with previous generation visible. |
| Chromium workflows | **7 passed** against the real disposable backend. The new index flow checks initial/unchanged counts, functions/imports/calls, parse-error replacement, explicit clear confirm/cancel, source preservation and 390px layout bounds. Desktop/mobile screenshots inspected. |
| Extension unit/navigation | **24 passed** against the regenerated compatible contract. |
| Native SDK integration | Passed against backend 0.8.0: browser-cookie/editor identities/fingerprints, feedback, restart and removal parity. |
| Installed native extension | Existing **0.5.0 VSIX passed** in an isolated VS Code 1.148.0 profile against the new backend: Chromium → restart → native job/finding/feedback parity, source navigation, synthetic model reader, source/index unchanged and backend survives editor exit. No new native index UI or real-model inference is claimed in 6A. |
| Setup/contracts/build/lint | Locked **offline** uv update to 0.8.0 reused existing dependencies; no new dependency. Generated shared contracts, dashboard production build, editor compile, Ruff check/format and diff whitespace checks passed. |
| Documentation | **30 Markdown files/links/fences, 25 JSON examples, all 36 API operations and 17 Mermaid diagrams checked.** README/API/setup/architecture/database/privacy/stages, 6A walkthrough and design decision updated. |
| CI | Existing suites automatically include the new backend/component/browser checks. Hosted execution is not claimed. |

The documented create-demo workflow was also exercised: two tracked files/two symbols, with 2 parsed on the first refresh and 2 reused on the second. Use the [6A walkthrough](stage-6a.md) to upgrade, run the two-file demo, inspect structure, verify unchanged-file reuse, select untracked inputs and test recovery/clear. Index data/history is managed separately from review retention. Parse/read/Git cancellation is cooperative; metadata is bounded and incomplete for dynamic Python. Backups can retain older metadata. Indexing is independent of model configuration; the user's separately installed Ollama/model was not changed or used by 6A validation. No project staging/commit/push occurred.

## Checkpoints 5A and 5B

Backend **0.7.0/API 1/schema 4**, dashboard **0.4.0**, extension **0.5.0**. The existing durable worker can use the offline deterministic reviewer or an explicitly configured Ollama-compatible local GGUF model. Schema 4 adds provider/options/stage columns, preserving history with a private pre-upgrade backup. One authenticated readiness operation brings the API to **28 operations**.

Local-model jobs bound context, response size and total waiting time; independently validate schema, paths and supplied changed-line locations; allow one invalid-output retry; and persist safe errors without fallback or partial results. Results disclose model/runtime/digest/context/attempt/latency and runtime-supplied token counts. No-checks cases, truncation and limitations are visible. Cancellation closes the wait; the separate runtime may continue computing. Validated finding text can quote source and is retained under existing feedback/deletion/retention controls. Attribution stays unknown.

Dashboard controls require explicit local-only confirmation, installed-tag selection and readiness. Changing origin/model/bounds invalidates readiness and discards obsolete responses. Native **Start Local Model Review** prompts for runtime/confirmation/model/scope, checks readiness and uses documented default bounds. Both clients retain a separately usable deterministic path; they never install/start/download a model.

Verified locally on **30 November 2026**:

| Check | Result |
| --- | --- |
| Backend suite | **129 passed**: existing regressions plus provider configuration, context/output boundaries, proxy/credential isolation, readiness/auth/CSRF, retry/deadline/cancellation, safe persisted failure, CLI/model-stub integration and additive legacy migration/history/idempotency preservation. |
| Shared Git reader | **20 passed**. |
| Dashboard unit/component | **25 passed**, including explicit model selection, setting invalidation, late-response discard and runtime errors. |
| Extension unit/navigation | **24 passed**, including readiness identity checks and model-selection consent/cancellation/empty/missing/error behaviour. |
| Actual backend/editor SDK integration | Passed: cookie/editor identities, fingerprints, feedback, restart and deletion parity. |
| Real installed model | **Four fixed synthetic API/worker runs completed**, one attempt each, about 8–10 seconds on M4/24 GB. Three intended issues flagged; clean-case false positive, misleading categories and broad/imprecise advice recorded. No sample code executed; source/index preservation checked. See the [sample report](model-verification.md). |
| Real browser flow | Passed: local-only confirmation, explicit Qwen tag/readiness, submission and persisted metadata, then matching lines 2–3 of the synthetic zero-divisor case. Layout/evidence inspected. |
| Chromium workflows | **6 passed**, including explicit local-only/model/readiness submission, persisted LLM001 evidence, invalid runtime rejection and desktop/390px model-control bounds. |
| Installed native package | **Final installed 0.5.0 VSIX passed** on VS Code 1.148.0: Chromium → restart → native job/finding/feedback parity; actual Qwen result and source navigation (11,629 ms provider time); source/index unchanged; backend survived editor exit. Native prompt decision logic is covered by unit tests; manual prompt-click automation was interrupted and is not claimed as completed. |
| Setup/build/contracts | Locked backend runtime/dependency setup, dashboard production build/API drift check, extension compile/package and Ruff check/format passed. VSIX has 15 entries, matching MIT/README/version/latest client code and no engine/tests/credential. Backend runtime dependency uses the already locked HTTPX2 version. |
| Documentation | README/API/setup/architecture/database/privacy/stages and 5A/5B walkthroughs updated; **28 Markdown files/links/fences, 21 JSON examples, 28 API operations and 14 Mermaid diagrams checked**; measured sample documents configuration, exact inputs and manual judgment. No accuracy, prompt-injection resistance, hosted CI or production-usage claim. |

The runtime/model were installed only after explicit owner approval into ignored `.local-runtime/`; cloud-disabled startup was confirmed, no login service or Git hook was installed. Owned runtime and preview services were stopped after verification. The project-local runtime, model and test artifacts were subsequently removed at the owner's request; setup now uses their separately installed Ollama, with the owner handling the model download. The [5B walkthrough](stage-5b.md) gives startup/shutdown, upgrade, package, dashboard/native and failure-check steps. Runtime metadata is not process/weights attestation. Models and binaries are not bundled in the VSIX or committed. All validation services/repositories used owned disposable state; no project staging/commit/push occurred.

## Checkpoint 4C

Backend 0.6.0/API 1/schema 3, dashboard 0.3.0, extension 0.4.0 add scope/status/date-filtered history pages, separate explicit usefulness ratings, retained-data disclosure, confirmed per-run/repository/global finished-history deletion, and global opt-in age/count retention. Seven new operations bring the API to 27. Migration backs up schema-1/2 databases and preserves original jobs/results; automatic retention starts disabled.

Deletion cascades jobs/findings/ratings/submission keys and detaches surviving retry parent links. Queued/running jobs are protected. The worker prunes enabled policy at startup and approximately every minute between jobs, with the same store logic for manual pruning. Original review results remain immutable; feedback is a usefulness signal, not ground truth. No full source/diff/prompt storage or model is introduced.

Verified locally on 29 November 2026:

| Check | Result |
| --- | --- |
| Backend suite | 114 passed: existing regressions plus migration/backup preservation, feedback upsert/membership, auth/CSRF, aware date/scope filters, deletion cascades/races, running protection, retry detachment/key expiry, startup/periodic retention, and CLI confirmations. |
| Shared Git reader | 20 passed. |
| Dashboard unit/component | 22 passed, including explicit feedback and filtered/paginated history requests. |
| Chromium workflows | 5 passed: prior inspection/review flows plus 21-run pagination, feedback persistence, deletion confirm/cancel, global policy/prune, source preservation, and expanded 390px data-controls bounds. History desktop/mobile screenshots inspected. |
| Extension unit/navigation | 18 passed, including encoded history/date filters and explicit feedback/deletion methods and membership protection. |
| Actual backend/editor integration | Passed: browser-cookie/editor job/result/feedback parity across restart and deletion with source preservation. |
| Actual native host / installed VSIX | Development-host flow passed; final installed 0.4.0 VSIX also passed Chromium → restart → VS Code identity/evidence/feedback flow on VS Code 1.148.0. Browser-written Not useful survived restart in the native document; editor-written Useful matched the cookie client. Backend survived editor exit. |
| Actual CLI workflow | Passed against an owned disposable service: filtered listing, feedback write/read, retention save/read, prune, single delete and global clear. No project Git state was changed. |
| Setup/build/contracts/package | Locked offline uv upgrade to backend 0.6.0, dashboard production build/API drift check, extension compile/package, Ruff check/format passed. VSIX has 14 entries, matching MIT/license/README/version/latest client code, and no engine/tests/credential. |
| Documentation | 24 Markdown files/links/fences, 18 JSON examples, all 27 API operations against OpenAPI, and 12 Mermaid diagrams checked. README/API/setup/architecture/database/privacy/stages and the 4C walkthrough updated. |
| CI | Existing backend/dashboard/native vertical jobs include the expanded suites. Hosted execution is not claimed. |

Use the [4C walkthrough](stage-4c.md) to upgrade, run the warning demo, filter/page history, rate findings, cancel/delete finished work, and try opt-in retention with disposable data. The 1,000-total-job cap remains; leave headroom with the finished-job count policy. Retention does not run while stopped, and long jobs can delay maintenance. Independent backups/open documents can retain deleted data. Feedback updates require refresh across clients; no live collaboration stream is claimed.

## Checkpoint 4B

Dashboard 0.2.0 and extension 0.3.0 expose review submission, selected-job progress polling, cooperative cancel, fresh-input retry, latest 20 persisted runs, open-by-ID, static findings, and checked evidence. They share backend 0.5.0/API 1/schema 2 with no new route or migration. Browser review links contain only a UUID. The editor uses native trees and read-only documents and requires the run to match its trusted registered workspace.

Evidence opening checks the original scope fingerprint, all selected untracked paths, finding membership, and validated added after-side ranges. Changed inputs refuse source navigation while keeping historical finding metadata. Finish-time staleness and already opened source views are historical; they are not continuously refreshed. No model or attribution inference is enabled.

Verified locally on 29 November 2026:

| Check | Result |
| --- | --- |
| Dashboard unit/component | 20 passed: prior inspection/auth cases plus review submission/idempotency, progress cleanup, cancel/retry, no-checks/skips, escaped findings, cross-repository/session errors, and stale/invalid evidence. |
| Chromium integration | 4 passed against a real disposable backend: existing inspection flows plus review scopes, explicit untracked opt-in, persisted IDs, reload/deep links, source highlighting, stale refusal, hunk navigation preserving the review link, and 390px review layout bounds. |
| Extension unit/navigation | 17 passed: existing transport/path checks plus review request headers/bodies, complete untracked evidence selection, cancellation/retry parent validation, schema/membership/hash/range checks, and plain-text detail. |
| Actual backend/client integration | Passed: browser-cookie/editor job and finding parity, matched source, completed results after service restart, session revocation/reconnect, stale evidence, and registration cascade. |
| Full browser → restart → VS Code workflow | Passed in the development host and final installed 0.3.0 VSIX on VS Code 1.148.0. Chromium created a review and opened evidence; after backend restart, the native host opened the identical job/finding IDs and validated source. Editor submission matched cookie-client metadata; final repository source/index were unchanged and backend survived editor exit. |
| Backend/shared-reader regressions | 104 backend tests and 20 shared-reader tests passed, including cancellation barriers and queue/restart recovery. |
| Builds/contracts/package | Dashboard production build, generated API drift check, extension compile/package, and Ruff passed. Final VSIX has 14 entries, matching MIT license, latest client code, and no tests, engine, or credential. |
| Documentation | 22 Markdown files/links/fences, 13 JSON examples, all 20 API operations against OpenAPI, and 11 Mermaid diagrams checked. README, API/setup/architecture/privacy and the 4B walkthrough updated. |
| Visual review | Native browser review controls and highlighted evidence inspected; automated mobile/desktop screenshots checked. Owned preview/service was stopped. |
| CI | Extension job now builds the dashboard, installs Chromium, and runs the vertical workflow. Hosted execution is not claimed. |

Use the [4B walkthrough](stage-4b.md) for the quantities.py warning, opening one job in both interfaces, stale navigation, cancellation/retry, restart, package installation, and test commands. Full history/retention/deletion remains 4C; jobs remain capped at 1,000 with registration-level cascade removal. Repository code is never executed during review.

## Checkpoint 4A

Backend 0.5.0/API 1/schema 2 adds durable review jobs/findings, one worker, normalized hashed-key idempotency, cooperative cancel, linked fresh-input retries, and explicit recovery. Queued work resumes with captured fingerprint preconditions; formerly running work becomes interrupted or honors persisted cancellation. Status and execution stage are separate. Findings are validated/deduplicated and committed atomically, with no partial result after failure/cancellation.

PY001 warns about newly introduced bare except/pass handlers on changed after-side lines. Before/after AST comparison and scoped baseline counts are conservative heuristics; parse/bound failures, skipped/deleted-only files, no-checks outcomes, and matching limitations are visible. Completion stores finish-time staleness, not a live freshness promise. No model or source attribution is inferred.

Verified locally on 29 November 2026:

| Check | Result |
| --- | --- |
| Backend regression suite | 104 tests passed, including new rule/validation, schema-1 upgrade/rollback/backup, idempotency/claim races, cancellation precedence, shutdown/recovery, result privacy, filters/auth/CSRF, and real-service CLI review/restart workflows. |
| Shared reader | 20 tests passed, including cooperative cancellation before another Git command. |
| Extension regression | 13 unit/navigation tests, actual backend/cookie-client parity integration, and the actual VS Code host smoke passed against the new backend. |
| Dashboard regression | 11 unit/component and 3 Chromium tests passed; production build passed. Removal confirmation now discloses review deletion. |
| Contracts/setup | Shared OpenAPI types regenerated and drift check passed; locked setup installed backend 0.5.0 without new runtime dependencies; the compatible HTTP-only VSIX rebuilt successfully. |
| Documentation/manual demo | The documented --review demo completed with exactly one PY001 finding at quantities.py:4–5. All 20 API operations match OpenAPI; 12 JSON examples validate, 20 Markdown files/links/fences check, and ten Mermaid diagrams parse. |
| CI | Existing jobs include the expanded suites; backend lint also checks the updated demo helper. Hosted execution is not claimed. |

The [4A walkthrough](stage-4a.md) shows submission, the expected quantities.py warning, poll/cancel/retry/restart semantics, and limits. The API reference now covers 20 operations, including five new review-job calls. Full source/diffs/prompts/raw exceptions are not retained; static finding text and local metadata are. Registration removal cascades its jobs/findings; backups can retain older records. Dashboard/editor review controls remain 4B and full retention/history controls remain 4C.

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

## Dashboard history batch-completion failure

Investigated on **2 December 2026**. [Run 46812908075](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/46812908075), commit 7e17202, confirms that the Intel runner pin acquired all six machines. Backend/engine Python 3.11 and 3.13 jobs and the native extension job passed. Only the dashboard job failed: the server became healthy at about 36 seconds, nine browser workflows passed, and the history test's default five-second global queued-count poll expired with one queued review remaining. No server-startup timeout was involved.

The history test now records its one original plus 20 submitted review IDs, waits up to 60 seconds for every owned result to be successfully completed, and only then enables retention. Its total bound is 120 seconds. Per-scenario retention reset prevents failure leakage; the old separate global queued/running polls are removed. Failed/cancelled/missing jobs are not accepted as successful completion. Product/API/schema/provider behavior, ordinary assertion limits and runner labels remain unchanged. CI also retains failure-only Playwright trace/error-context files for seven days.

The original assertion was reproduced locally with a disposable worker delayed by 1.25 seconds per iteration; the fixed test passed the same controlled slowdown in **30.9 seconds**. All **10 browser workflows passed in CI mode (32.5 seconds)**, **41 dashboard unit/component tests passed**, and the production TypeScript/Vite build passed. Workflow YAML validation confirmed only the failure-diagnostics step/ID were added; runner matrices, permissions and existing commands were preserved. **41 Markdown files/links/fences, 38 JSON examples and all 46 API operations checked**; diff checks passed. No real model/agent hook or user service was used. The owner must push this change for a new hosted result; no project staging/commit/push occurred. See [completion and diagnostics setup](setup.md#background-review-completion-and-failure-diagnostics).

## GitHub-hosted runner acquisition failure

Investigated on **2 December 2026**. [Run 46669243963](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/46669243963), attempt 1 at commit 2b06950, failed overall after five jobs could not acquire hosted runners. The authenticated Actions/check annotations confirmed the runner-acquisition failure and macOS ARM capacity constraint. Dashboard, extension, backend (3.11/3.13) and engine (3.11) were cancelled with no assigned runner and no executed steps; engine (3.13) acquired a runner and passed. This was not a test assertion, dependency installation or Playwright startup failure.

The workflow now pins all four jobs to GitHub's documented standard **macos-15-intel** label, moving the six matrix executions away from the affected ARM pool while preserving macOS and Python 3.11/3.13 coverage. Node/Playwright/editor downloads retain their normal architecture detection. Test commands, timeouts, product/API versions and runtime behavior are unchanged.

Local checks: **208 backend, 41 dashboard and 30 extension tests passed**, plus Ruff check/format. The extension's initial restricted local attempt could not bind test sockets; the permitted loopback rerun passed all 30. No product defect was inferred from those sandbox-only errors. The hosted Intel workflow must execute after the owner pushes this change; it has not been rerun here. No project staging/commit/push occurred. See [runner setup](setup.md#github-actions-runner-selection).

## Dashboard CI startup handling

The [reported dashboard run](https://github.com/hemantsoni23/CodeTrace-AI/actions/runs/46585494781) timed out waiting 20 seconds for the test backend's health endpoint, before browser tests started. That excerpt does not identify the stalled phase. The run returned 404 through the available unauthenticated GitHub API/browser session, so its full hosted logs were not inspected. A local `CI=true` reproduction passed all nine workflows with the original limit; hosted slowness remains an inference rather than a confirmed root cause.

The harness now permits 120 seconds for health readiness, streams unbuffered startup phases and Uvicorn lifecycle output, and dumps Python thread stacks at 90 seconds if initialization has not completed. Fixture Git commands are isolated from global/system configuration and bounded at 15 seconds. The CI browser step enables `pw:webserver` readiness diagnostics and has a ten-minute outer limit. Health gating, fresh-service ownership, browser-test timeouts and production behavior remain unchanged.

Verified locally on **1 December 2026**: all **9 browser workflows passed** in CI mode with the updated harness; a simulated 25-second cold start reproduced the original 20-second failure and passed with the new limit; a stalled fixture Git process failed at its 15-second bound with its startup phase visible. Dashboard production build, Ruff check/format, documentation checks and diff checks passed. No hosted success is claimed; the owner must push and run the updated workflow. No project staging/commit/push occurred.

## Extension CI launch fix

The macOS extension job failed before startup because `@vscode/test-electron` 2.5.2 expected `Contents/MacOS/Electron`; current VS Code bundles use `Contents/MacOS/Code`. The dependency and npm lockfile now select 3.1.0, which resolves the executable from the app bundle metadata ([upstream fix](https://github.com/microsoft/vscode-test/issues/349)). CI already uses the required Node 22.

The eight TypeScript tests and a fresh-download `npm run test:host` passed locally with VS Code 1.148.0 on macOS arm64, without an executable override. The smoke covered scopes, diff/hunk navigation, untracked inspection, restart, and unchanged source/index content. A clean `npm ci` and VSIX packaging also passed. The updated hosted workflow still needs to run after the owner pushes this fix.

## Existing foundations

Stage 1 implemented trusted editor selection, isolated Python stdio, staged/index versus saved/disk snapshots, diff/range navigation, exclusions/limits, and local packaging. Its original 22 Python tests, 8 TypeScript/process tests, development-host smoke, and installed-VSIX smoke passed at that checkpoint. Two additional shared-reader metadata tests brought the suite to 24 at 2B. After retiring five stdio/dispatcher tests in 3B, 19 shared-reader tests remain, alongside the new HTTP/host suites.

Checkpoint 2A introduced explicit loopback service lifecycle, token/discovery/lock files, typed API/schema, browser sessions, Origin/CSRF/Host checks, safe errors, and bounded requests. Its original 33 backend tests passed. Those authentication/lifecycle checks are retained in the expanded 2B suite. Registrations persist across restart; browser sessions do not.

## Environment and limitations

Local execution uses macOS, Python 3.13.7, Git 2.50.1, Node 22.18.0, and VS Code 1.148.0. The backend is version 0.15.0 with API version 1 and database schema 8; dashboard/extension are 0.9.0. Python 3.11 and VS Code 1.95 minimums are declared; their complete matrix remains unverified locally. Backend support initially targets macOS/POSIX.

- Only saved UTF-8 Python source is inspected; unsaved buffers are excluded.
- Unsupported, binary, conflicted, symlink, excluded, and oversized content is skipped explicitly.
- History-based rename/detached-HEAD integration fixtures remain a gap. Rename metadata and invalid UTF-8 filename display have synthetic coverage; tests/demo do not create commits.
- Review execution has one narrow warning rule and an optional separately installed local model, with CLI/API and both-client controls. The small documented model sample is not an accuracy benchmark.
- Review/index jobs share a 1,000-job cap. Review-only opt-in terminal retention and confirmed per-run/bulk deletion are available; index clearing and provenance retention are separate. Registration removal cascades their metadata.
- Registration config is fixed at creation; changing it currently requires explicit removal/re-registration. Active selection is shared state, while inspection routes always use an explicit repository ID.
- Filesystem edits can race collection. Fingerprints identify collected input and can reject stale subsequent diff requests; they are not an atomic filesystem snapshot or proof of authorship.
- In-flight reads may complete after metadata removal. Backup copies retain historical registration metadata until separately deleted.
- Basic dashboard keyboard and mobile checks passed. Full accessibility/theme audits, editor multi-root/untrusted-workspace UX, additional platforms, and independent security review remain release work.
- Dashboard filesystem/selection updates require explicit refresh. Chromium was tested; other browser engines remain unverified.

No project files have been staged, committed, pushed, or published by the implementation agent.
