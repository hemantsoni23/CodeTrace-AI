# Delivery stages

Each stage ends at a runnable checkpoint with a short report: what works, verification performed, remaining gaps, relevant files, and a suggested commit message. The project owner commits and pushes manually.

| Stage | Outcome | Status |
| --- | --- | --- |
| 1. Workspace and changes | Trusted local workspace, Python stdio engine, staged/unstaged file lists, snapshot diffs, and range navigation. | Implementation complete; ready for owner test/push. See [walkthrough](stage-1.md) and [verification](status.md). |
| 2. Offline review | AST findings, evidence validation, cancellable runs, SQLite history, feedback, and deletion. | Next stage. |
| 3. Tests and evaluation | Broader unit/integration coverage, labelled fixtures, measured findings/misses, and reproducible reports. | Planned after a substantial review implementation. |
| 4. Local AI review | An explicitly selected installed local model, validated output, clear provider failures, and measured real-model behaviour. | Planned. |
| 5. Recorded provenance | Distinct user labels and recorded agent evidence, neutral event schema, and a verified opt-in adapter. | Planned; Codex is the first candidate, with model identity recorded only when observed. |
| 6. Portfolio release | Manual UX checks, dependency notices, screenshots/demo, clean-profile installation, and concise setup/evaluation documentation. | Planned. |

Stage 1 includes focused foundation tests and local packaging so its behaviour can be tried independently. This does not replace the broader testing/evaluation milestone or make the project a finished AI reviewer.

Suggested Stage 1 commit message: `feat: add local workspace and change inspection`.
