# 0016: persist evaluations in the shared service and FIFO

Date: 13 December 2026. Status: accepted for checkpoint 8A.2.

The offline evaluation foundation already defines corpus identity, execution and scoring. Service consumers need durable job/report history, coherent cancellation/recovery and original dataset metadata. Add persistence and authenticated lifecycle around those shared services.

Schema 8 adds source-free dataset manifests keyed by complete asset SHA-256 and evaluation job/report rows. First submission atomically pins the manifest, selected options, evaluator/policy version and queued job. Catalog reads describe currently installed bundles without writing state; each job returns its original manifest. Raw before/after corpus source stays in the installed package, not the database.

Use the existing global FIFO and capacity across reviews, index jobs and evaluations. One active worker runs the shared evaluator in a thread and records attempted-case progress. Verify the pinned dataset/evaluator before execution. A changed input fails visibly. Queued jobs survive restart; running jobs become interrupted, requiring explicit retry. Retry keeps the original dataset hash and records a new job/evaluator identity.

Validate reports against the typed source-free schema, job/dataset/configuration identity, selected case IDs and aggregate counts. Budget the complete metadata/report response within 4 MiB. Successful execution can contain misses/false positives; case failures/timeouts retain inspectable partial outcomes. Invalid/oversized/fatal output is failed without a report. Cooperative cancellation can retain a cancelled report; durable cancellation wins over a late successful commit. Shutdown discards interrupted results and preserves queued work.

Evaluation data is independent of registrations and review retention. Explicit terminal deletion clears the row/key/report, nulls child retry links and collects an unreferenced manifest. Public bundled assets remain installed, and backups/exports remain independent. At most 100 manifests and the existing shared job capacity are retained.

Keep offline CLI semantics and add separate service commands using normal discovery/authentication, idempotency and exclusive private exports. Regenerate the shared API contract; clients remain 0.9.0. Backend becomes 0.15.0/API 1/schema 8 with 54 operations/43 paths and no new dependency. Dashboard/model evaluation follows in 8A.3; draft labels and unevaluated provenance remain explicit. See the [walkthrough](../stage-8a-2.md) and [protocol](../evaluation.md).
