# Architecture

```mermaid
flowchart LR
    UI[VS Code native change tree] -->|versioned JSON lines over stdio| Engine[Python engine]
    Engine --> Git[Read-only Git metadata and blobs]
    Engine --> Disk[Bounded saved-file reads]
    Engine -->|ephemeral snapshots| UI
    UI --> Diff[Read-only diff and range navigation]
```

The extension handles trust, workspace selection, interpreter settings, change display, and navigation. It starts a single Python child on an explicit command, with `-I` and an absolute bundled launcher. Repository modules and `PYTHONPATH` cannot replace engine imports. No shell is used to launch the engine.

The engine is bound to the canonical repository root. It reads NUL-delimited Git raw metadata and blob objects. Staged changes compare HEAD with the index; a repository without an initial commit has an empty staged baseline. Unstaged changes compare the index with saved disk content. Untracked paths are listed separately and require explicit selection before reading.

External diff drivers, text-conversion filters, filesystem monitors, and hooks are disabled for engine commands. The engine runs no repository code, tests, installs, or model calls. Git commands have a 15-second timeout and bounded output. Source snapshots have file-count, file-size, and total-context limits; unsupported content is flagged rather than silently analysed.

The repository layer computes before/after snapshots, changed ranges, and display diffs. A scope/content fingerprint identifies the collected data. The extension opens those snapshots through a read-only content provider. New-side ranges navigate within the after snapshot; deleted ranges navigate within the before snapshot. Neither is assumed to match an unsaved editor buffer.

Collection is performed off Python's event loop. Request handling is sequential. The extension correlates response IDs, bounds startup/request timeouts, and requires explicit restart after a crash. No database, HTTP listener, model provider, or whole-repository index is part of Stage 1.

These boundaries reduce accidental path escape and execution through common Git integrations; they do not make trusted local tooling into a sandbox. Concurrent filesystem changes remain a limitation.

References: [VS Code tree views](https://code.visualstudio.com/api/extension-guides/tree-view), [workspace trust](https://code.visualstudio.com/api/extension-guides/workspace-trust), and [Git diff](https://git-scm.com/docs/git-diff).
