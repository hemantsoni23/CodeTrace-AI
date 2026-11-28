# Local processing

Stage 1 makes no network requests and has no account, telemetry, hosted backend, database, or model integration. It reads Git metadata and bounded source snapshots to display local diffs. Source and diffs exist in process/editor memory; CodeTrace does not persist them to disk.

Diagnostic output is limited to engine errors and lifecycle information. It does not deliberately dump source, diffs, or prompts. VS Code itself may retain editor/workspace state independently.

Default exclusions include `.env*`, key/certificate files, credential/secret-named components, virtual environments, build output, and common generated directories. Additional patterns can be configured. Git ignore rules apply to untracked candidates. Tracked files follow Git's tracked-file semantics even when matched by `.gitignore`; CodeTrace's privacy exclusions still apply. Filtering is not a guarantee that no sensitive content is present.

Paths are validated by both the engine and extension. Symbolic links, traversal, and `.git` contents are excluded. Repository code is not executed, and Git state is not modified by inspection. Workspace trust is required, but it is not a sandbox for Git or the configured interpreter.

Future model calls, persisted history, and recorded provenance will introduce separate data-handling requirements when those stages are implemented.
