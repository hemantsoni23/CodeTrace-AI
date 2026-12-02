# 0014: comparison state and finding filters belong in the clients

Date: 2 December 2026. Status: accepted for checkpoint 7C.2.

The historical comparison service already owns matching and supplies two immutable saved results. Clients need stable baseline/candidate selection while browsing paginated history, clear filtering semantics and checked source navigation without adding another persisted workflow.

Keep explicit run UUIDs and view filters in connected client memory. Request one comparison GET and validate requested roles/repository, result identity, bounded finding references, group cardinalities and complete counts. Cancellation, superseded reads and connection/repository changes discard obsolete responses. No client reproduces the versioned matching algorithm.

Severity/category/rule/literal-path filters operate on saved findings. Comparison-group status filters operate on returned groups. Any matching member keeps its entire group visible, including ambiguous members; original finding/group totals remain visible and unchanged. Filtering creates no job, feedback or provenance record. Browser text rendering and native plain-text reports keep model prose inert.

Explicit history refresh and local history mutations invalidate reports. UUID pins remain except for native confirmed history deletion, which resets the selected review and comparison IDs. External changes require another comparison/refresh/evidence read; there is no polling subscription or persistent comparison cache. Deleted history clears the current report. Reconnect clears connected selections, and open editor documents may retain independent historical copies.

Evidence is a separate operation: reload the retained original job, verify identity and finding fingerprint, request its original scope/hash/full untracked selection, then validate path and after-side location before showing read-only source. Refuse stale source while preserving historical results. Guards apply at the read instant and do not prove continuous freshness.

No route, migration, backend version or dependency change is needed. Clients become 0.9.0 and require backend 0.13.0/comparison capability for this feature. The [walkthrough](../stage-7c-2.md) and [status](../status.md) record the runnable checkpoint and evidence. Real capture and evaluation remain independent work.
