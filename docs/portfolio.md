# Describing CodeTrace honestly

**Project:** a local Python change-review platform with a React dashboard, native VS Code extension and CLI sharing one FastAPI/SQLite backend.

Suitable resume points, adapted to your own contribution:

- Built a local code-review platform with shared authenticated APIs, persistent jobs, cancellation/retry, idempotency and restart recovery across browser, editor and CLI clients.
- Implemented bounded Git snapshot inspection, fingerprint-checked evidence, incremental Python metadata/search and optional validated local-model review context.
- Added reproducible synthetic evaluation, human issue judgments and compatible saved-run comparisons, with unit, integration, browser and native-editor validation.

Demonstrate the [synthetic workflow](demo.md), explain the tradeoffs in [architecture](architecture.md), and show [release evidence](release.md). Good interview topics include stale input handling, atomic publication, one-worker queue tradeoffs, cookie/CSRF versus bearer auth, migration recovery, output validation and conservative provenance.

Do not claim production adoption, independent security certification, automatic AI authorship detection, broad static-analysis coverage, or model accuracy improvements. The 24-case corpus has draft labels and a public holdout. Local timing/scale samples are specific observations, not throughput guarantees. The 1.0 release is a bounded local MVP; see the README for supported features and limits.
