# Local processing

## Stage 1 inspector

Stage 1 makes no network requests and has no account, telemetry, hosted backend, database, or model integration. It reads Git metadata and bounded source snapshots to display local diffs. Source and diffs exist in process/editor memory; CodeTrace does not persist them to disk.

Diagnostic output is limited to engine errors and lifecycle information. It does not deliberately dump source, diffs, or prompts. VS Code itself may retain editor/workspace state independently.

Default exclusions include `.env*`, key/certificate files, credential/secret-named components, virtual environments, build output, and common generated directories. Additional patterns can be configured. Git ignore rules apply to untracked candidates. Tracked files follow Git's tracked-file semantics even when matched by `.gitignore`; CodeTrace's privacy exclusions still apply. Filtering is not a guarantee that no sensitive content is present.

Paths are validated by both the engine and extension. Symbolic links, traversal, and `.git` contents are excluded. Repository code is not executed, and Git state is not modified by inspection. Workspace trust is required, but it is not a sandbox for Git or the configured interpreter.

Future model calls, persisted history, and recorded provenance will introduce separate data-handling requirements when those stages are implemented.

## Stage 2A service

The new backend/CLI use loopback HTTP only. The backend does not read repositories, connect to a database/model, or make external network calls. No telemetry or observability exporter is configured. The API's status response explicitly marks database/model as unconfigured.

The private data directory stores an access token, process lock, and discovery metadata containing the port/instance/PID. Directory/file permissions are checked before use. The token is not printed; diagnostics may show its file path. Credential values, cookies, CSRF secrets, and submitted body/exception text are not deliberately included in logs or safe API errors. Access logging is disabled, credentials in query parameters are rejected, and responses are non-cacheable.

Browser session IDs and CSRF secrets are held in bounded process memory, with hashed session IDs as lookup keys. Cookies are HTTP-only and SameSite=Strict, scoped to `/api/v1`, and expire after an hour by default. The cookie has no Secure flag on loopback HTTP. Sessions disappear at restart; the access token remains in its private file. Browser origin/CSRF checks and local file permissions do not protect against malware running as the same user.

To remove service state, first stop that service and then remove only its configured data directory. For token rotation, stop all clients/service, remove its `access.token`, and explicitly restart; old credentials and browser sessions then fail. Do not delete state while the service is running. No repository files are involved in service-state deletion.

Future shared repository/review workflows will add explicit allowlisting, database retention/deletion, and optional loopback model calls. Their data handling will be documented when implemented. The no-network/no-storage description above applies specifically to the Stage 1 inspector, not the new local HTTP transport and credential metadata.
