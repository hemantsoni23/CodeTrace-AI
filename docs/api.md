# CodeTrace API reference

This document covers every HTTP endpoint implemented through checkpoint **3B**, including addresses, authentication, request bodies, query parameters, responses, and errors. The dashboard and editor reuse the 15 existing API operations; 3B adds no routes. Example IDs, timestamps, and fingerprints are illustrative; use values returned by your running service.

## Connection and setup

| Item | Value |
| --- | --- |
| Default origin | `http://127.0.0.1:8765` |
| API base address | `http://127.0.0.1:8765/api/v1` |
| API version | `1` |
| Service version | `0.4.0` |
| Request/response format | JSON; body-bearing requests use `Content-Type: application/json` |
| Authentication | Local bearer token, or an opaque browser session with the rules below |
| Generated contract | Authenticated `GET /api/v1/schema`; export with the CLI |

Start from the project root:

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage2b
```

The foreground service prints its address and token-file path, never the token value. Use `--port` for a different nonprivileged port. Host and Origin must match the exact configured `127.0.0.1:<port>` authority; `localhost` is not an alias. There is no public-network binding, proxy support, redirect following, or permissive CORS.

To export a machine-readable contract for an API client such as Postman:

```sh
backend/.venv/bin/codetrace-server schema --data-dir /tmp/codetrace-stage2b > /tmp/codetrace-openapi.json
```

The exported schema includes the configured server URL, request/response models, validation constraints, and authentication schemes. It contains no live credentials or repository source. Interactive Swagger/ReDoc pages are not enabled.

## Authentication and common headers

### CLI, extension, and API tools

Use `Authorization: Bearer <local access token>`. The token is stored in `access.token` inside the selected private data directory. The CLI reads it automatically; the extension reads its configured private Token File and sends bearer-authenticated GET requests to the exact loopback Service URL. In an API tool, use a local secret variable and avoid exporting a collection with a real token.

For the curl examples below, prepare a private header file in a second terminal. This keeps the credential out of command arguments, URLs, and shell history:

```sh
api_base=http://127.0.0.1:8765/api/v1
api_auth_file=$(mktemp /tmp/codetrace-api-headers.XXXXXX)
{
  printf 'Authorization: Bearer '
  tr -d '\r\n' < /tmp/codetrace-stage2b/access.token
  printf '\n'
} > "$api_auth_file"
```

`mktemp` creates a private file. Do not print or commit it. Remove it after testing with `rm "$api_auth_file"`.

### Browser session

Sign-in exchanges the local token for an HTTP-only, SameSite=Strict `codetrace_session` cookie, scoped to `/api/v1`. The cookie is not Secure because this service deliberately uses loopback HTTP. The response contains a separate `csrf_token` for memory-only browser use. Sessions expire after one hour by default, are capped at 64, and are invalidated by service restart. Re-authenticating rotates the session and revokes its previous cookie.

| Request | Required proof |
| --- | --- |
| Bearer-authenticated request | `Authorization`; Origin can be omitted, but a supplied foreign Origin is rejected. |
| Cookie-authenticated read | Valid session and expected Origin, or valid session plus `X-CSRF-Token` when Origin is absent. |
| Cookie-authenticated mutation | Valid session, exact expected Origin, and `X-CSRF-Token`. |
| Session creation | Exact expected Origin and local token in the JSON body. |
| Read-only session inspection | Exact expected Origin and valid cookie; no CSRF value required. |

The inspection POST restores the page's CSRF value after reload without renewing or mutating its session. Tokens must not be put into browser storage, webviews, URLs, logs, or exported examples. All foreign/null origins, cross-site fetch metadata, and duplicate security-sensitive headers are rejected.

## Endpoint index

All paths below are relative to `http://127.0.0.1:8765` unless the port is overridden.

| Method | Address | Success | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/health` | 200 | Public minimal readiness. |
| GET | `/api/v1/status` | 200 | Authenticated service/database status. |
| GET | `/api/v1/schema` | 200 | Generated OpenAPI contract. |
| POST | `/api/v1/session` | 201 | Exchange local token for a browser session. |
| POST | `/api/v1/session/inspect` | 200 | Read session CSRF value and remaining lifetime. |
| DELETE | `/api/v1/session` | 204 | Revoke session and clear its cookie. |
| POST | `/api/v1/service/stop` | 200 | Request graceful shutdown. |
| POST | `/api/v1/repositories` | 201 | Explicitly register a trusted Git root. |
| GET | `/api/v1/repositories` | 200 | Paginated persisted registration metadata. |
| GET | `/api/v1/repositories/active` | 200 | Get the shared active selection. |
| PUT | `/api/v1/repositories/active` | 200 | Switch or clear the active selection. |
| GET | `/api/v1/repositories/{repository_id}` | 200 | Registration plus current branch/HEAD. |
| DELETE | `/api/v1/repositories/{repository_id}` | 204 | Remove registration metadata only. |
| GET | `/api/v1/repositories/{repository_id}/changes` | 200 | Scoped change metadata, without source. |
| GET | `/api/v1/repositories/{repository_id}/diff` | 200 | Bounded source snapshots and diff/hunks. |

Within `/api/v1`, only health is public. Session creation/inspection use their special browser proofs; other endpoints require bearer or session authentication. Every `{repository_id}` is a UUID returned by registration; invalid UUID syntax produces 422. Read requests have no JSON body. Mutations without a documented body require no body.

### Dashboard documents

`GET http://127.0.0.1:8765/` returns the public built HTML shell (200, `text/html`), and `GET /assets/{path}` returns its public static JS/CSS assets (200 with the corresponding content type). Neither accepts a JSON body or credentials. The shell contains no credentials or repository data; repository API calls still require authentication. HEAD is supported for static assets. Missing assets return 404; a missing dashboard build returns 503 `DASHBOARD_NOT_BUILT` with the setup command. Unsupported document paths return 404 rather than masking API errors with HTML.

Host/Origin checks apply to documents too. The shell/assets use `Cache-Control: no-store`, `Cross-Origin-Resource-Policy: same-origin`, and a CSP allowing only same-origin scripts, styles, images, and connections, with inline script, framing, base URLs, and foreign form targets blocked. API responses retain their stricter `default-src 'none'` policy. Static files cannot follow symlinks outside the build directory. These document routes are excluded from API OpenAPI; browser and editor types in `contracts/api.d.ts` are generated from the API contract.

## Service endpoints

### GET /api/v1/health

**Address:** `http://127.0.0.1:8765/api/v1/health`. No body, query parameters, or credentials are required. Foreign Host/Origin checks still apply.

```sh
curl --fail-with-body "$api_base/health"
```

Response, **200**:

```json
{"service":"codetrace","status":"ready","api_version":1}
```

The endpoint exposes no paths, token, instance ID, or database/model details. Startup must initialise the database before advertising readiness; this response does not promise that a model or review pipeline exists.

### GET /api/v1/status

Authenticated; no body or query parameters.

```sh
curl --fail-with-body --header @"$api_auth_file" "$api_base/status"
```

Response, **200**:

```json
{
  "api_version": 1,
  "service_version": "0.4.0",
  "instance_id": "11111111-1111-4111-8111-111111111111",
  "uptime_seconds": 42,
  "capabilities": ["service", "sessions", "repositories", "changes"],
  "database": "ready",
  "schema_version": 1,
  "registered_repositories": 1,
  "model": "not_configured"
}
```

Database failures return a safe 503 error. Uptime and instance ID change on restart. Public health remains deliberately minimal.

### GET /api/v1/schema

Authenticated; no body. Returns an OpenAPI JSON document with `servers`, `paths`, request/response `components.schemas`, and bearer/session `securitySchemes`.

```sh
curl --fail-with-body --header @"$api_auth_file" "$api_base/schema" --output /tmp/codetrace-openapi.json
```

Use this document to inspect precise schemas or import the API into a local tool. `/docs`, `/redoc`, and a public `/openapi.json` are not available.

### POST /api/v1/service/stop

Authenticated mutation; no body. A cookie client needs Origin plus CSRF; a bearer client does not.

```sh
curl --fail-with-body --request POST --header @"$api_auth_file" "$api_base/service/stop"
```

Response, **200**: `{"status":"stopping"}`. The service requests shutdown after sending the acknowledgement. In-flight read-only inspection may finish during process cleanup. The CLI `stop` command also waits for the listener to close; the HTTP acknowledgement itself is not a promise that the process has already exited. Embedded instances without a shutdown callback return 409 `SHUTDOWN_UNAVAILABLE`.

## Browser session endpoints

### POST /api/v1/session

Required headers: exact `Origin: http://127.0.0.1:8765` and `Content-Type: application/json`.

Request body:

```json
{"token":"<value from the private access.token file>"}
```

`token` is the 43-character URL-safe token generated by the service. It is required; extra fields are rejected. In a command-line test, supply a protected JSON request file with `--data-binary @<private-file>` rather than putting a real credential into an argument. Delete that temporary file afterwards.

Response, **201**, with `Set-Cookie`:

```json
{"authenticated":true,"csrf_token":"<session CSRF value>","expires_in":3599}
```

Possible errors: 401 for a well-formed but incorrect token, 403 for missing/foreign Origin, 422 for invalid JSON/token shape or extra fields, 429 for session capacity, and 413 for an oversized request.

### POST /api/v1/session/inspect

Required: exact Origin and a valid session cookie. No request body or CSRF header. Returns **200** with the same response shape as sign-in and the existing CSRF value. Neither session ID nor expiry is renewed. A missing/expired session is 401; missing/foreign Origin is 403.

### DELETE /api/v1/session

Authenticated mutation; no body. Cookie clients need Origin and `X-CSRF-Token`. Returns **204**, clears the cookie, and revokes the supplied session. A previously captured cookie then fails authentication. Bearer-authenticated requests may also clear/revoke a supplied cookie. There is no sign-out of unrelated sessions or token rotation endpoint.

## Repository data

### Repository record

Registration, detail, and list endpoints share these fields:

| Field | Meaning |
| --- | --- |
| `id` | Opaque registration UUID, used in subsequent URLs. |
| `root` | Canonical absolute root, stored locally and returned only to authenticated clients. |
| `name` | Display name; defaults to the root's directory name. |
| `exclusions` | Additional patterns; built-in sensitive/generated-file exclusions always remain enabled. |
| `limits` | Per-repository file count, file size, and combined source-context limits. |
| `created_at`, `updated_at` | UTC metadata timestamps. Config is currently fixed at registration. |
| `is_active` | Whether this is the shared active selection. It does not change explicitly addressed inspection requests. |

Registration/detail responses additionally contain live `branch` and `head`; `head` is null before the first commit. List/active responses are persisted metadata only and do not run Git or imply that a root is currently available.

### POST /api/v1/repositories

Authenticated mutation. The body explicitly authorises one local Git root:

```json
{
  "root": "/tmp/codetrace-stage2b-demo",
  "trusted": true,
  "name": "Demo repository",
  "make_active": true,
  "exclusions": ["generated/*", "private_module.py"],
  "limits": {
    "max_files": 20,
    "max_file_bytes": 524288,
    "max_context_bytes": 204800
  }
}
```

| Request field | Required | Default and constraints |
| --- | --- | --- |
| `root` | Yes | Absolute path, 1–4096 characters, no NUL or `..` components. Final root/Git metadata symlinks are rejected. Selected aliases such as macOS `/tmp` are resolved to their canonical path. |
| `trusted` | Yes | JSON boolean **true**; false, missing, strings, and numeric substitutes are rejected. |
| `name` | No | Root directory name; supplied value is trimmed and must be 1–100 characters. Null also uses the default. |
| `make_active` | No | False. A new registration becomes active when no selection exists; true also switches away from an existing selection. |
| `exclusions` | No | Empty list; up to 100 patterns, each 1–200 characters. |
| `limits.max_files` | No | 20; integer 1–100. |
| `limits.max_file_bytes` | No | 524288 (512 KiB); integer 1024–2097152. |
| `limits.max_context_bytes` | No | 204800 (200 KiB); integer 1024–2097152. Counts old and new source together. |

The body and nested limits reject unknown fields. Omitted limit fields retain their defaults. At most 100 roots can be registered. Configuration is immutable in this checkpoint; remove and re-register to change it, receiving a new registration ID.

```sh
curl --fail-with-body --request POST --header @"$api_auth_file" \
  --header 'Content-Type: application/json' \
  --data '{"root":"/tmp/codetrace-stage2b-demo","trusted":true,"name":"Demo"}' \
  "$api_base/repositories"
```

Response, **201**:

```json
{
  "id": "22222222-2222-4222-8222-222222222222",
  "root": "/private/tmp/codetrace-stage2b-demo",
  "name": "Demo",
  "exclusions": [],
  "limits": {"max_files":20,"max_file_bytes":524288,"max_context_bytes":204800},
  "created_at": "2026-11-28T10:00:00+00:00",
  "updated_at": "2026-11-28T10:00:00+00:00",
  "is_active": true,
  "branch": "main",
  "head": null
}
```

Branch names depend on the local repository. Duplicate canonical roots return 409 `REPOSITORY_ALREADY_REGISTERED`. A relative/traversing root is 400 `INVALID_ROOT`; a subdirectory instead of the repository root is 400 `SELECT_REPOSITORY_ROOT`. A missing root is 409 `REPOSITORY_UNAVAILABLE`. Registering a non-repository returns 400 `NOT_A_REPOSITORY`.

### GET /api/v1/repositories

Authenticated; no body. Query parameters: `limit` (default 50, 1–100), `offset` (default 0, 0–100000).

```sh
curl --fail-with-body --header @"$api_auth_file" "$api_base/repositories?limit=10&offset=0"
```

Response, **200**: `{"items":[<repository records>],"total":1,"limit":10,"offset":0}`. Empty results use `items: []`. Ordering is creation timestamp then ID. The total/page are read from one database transaction; pagination is not a frozen view across separate requests while registrations change.

### GET /api/v1/repositories/{repository_id}

Authenticated; UUID path parameter, no body. Returns **200** with a repository record plus live branch/HEAD. The root and Git metadata identity are revalidated before Git is run. Missing registration is 404; unavailable/replaced roots are 409. The record remains listed so it can be removed even if the files are gone.

```sh
api_repo_id='<ID returned by registration>'
curl --fail-with-body --header @"$api_auth_file" "$api_base/repositories/$api_repo_id"
```

### GET /api/v1/repositories/active

Authenticated; no body or parameters. Returns **200**: `{"repository":<repository record>}` or `{"repository":null}`. This is shared persisted selection metadata, not a new trust grant or live Git probe.

### PUT /api/v1/repositories/active

Authenticated mutation. Body to switch:

```json
{"repository_id":"22222222-2222-4222-8222-222222222222"}
```

Body to clear: `{"repository_id":null}`. No other fields are accepted. A non-null target must exist and pass current root/metadata identity checks.

```sh
curl --fail-with-body --request PUT --header @"$api_auth_file" \
  --header 'Content-Type: application/json' \
  --data "{\"repository_id\":\"$api_repo_id\"}" "$api_base/repositories/active"
```

Response, **200**: the same active-selection shape as GET. Inspecting `/repositories/{id}/...` always targets that ID, irrespective of the current active selection.

### DELETE /api/v1/repositories/{repository_id}

Authenticated mutation; UUID path parameter, no body. Returns **204**. Only the registration/configuration row is deleted; the active selection is cleared if it referenced this row. Repository files, `.git`, index, and commits are never deleted. No persisted snapshots or review rows exist in 2B. Future dependent review/index deletion rules must be defined when those tables are introduced.

```sh
curl --fail-with-body --request DELETE --header @"$api_auth_file" "$api_base/repositories/$api_repo_id"
```

Unknown/already removed registration is 404 `REPOSITORY_NOT_FOUND`. An in-flight inspection that was already authorised may complete; removal does not cancel jobs or running reads in this checkpoint. Private backups may still contain historical registration metadata.

## Change and diff endpoints

### Shared query parameters

| Parameter | Default | Meaning |
| --- | --- | --- |
| `scope` | `unstaged` | `staged`, `unstaged`, or `untracked`; `both` is not accepted. |
| Repeated `path` | None | Required only for `untracked`, 1–20 explicit relative paths. Each is 1–4096 characters. Ignored/unsafe paths are rejected. Not accepted for staged/unstaged. |
| `snapshot_hash` | None | **Diff only:** optional 64-character lowercase SHA-256 fingerprint from a previous change response. A mismatch returns 409 `SNAPSHOT_CHANGED`. |

Staged compares HEAD with the index, including empty HEAD before an initial commit. Unstaged compares the index with saved disk content; unsaved editor buffers are excluded. Untracked paths are never merged into another scope implicitly. Paths and metadata identities are validated again on every inspection. One inspection runs at a time per service; a request that cannot acquire the reader slot within one second returns 409 `BUSY`.

### GET /api/v1/repositories/{repository_id}/changes

Authenticated; UUID path plus the shared query parameters (except `snapshot_hash`). No body. It reads a bounded snapshot to compute metadata/fingerprints, but returns no `before`, `after`, or `diff` source fields.

```sh
curl --fail-with-body --header @"$api_auth_file" \
  "$api_base/repositories/$api_repo_id/changes?scope=unstaged"
```

Response, **200**:

```json
{
  "repository_id": "22222222-2222-4222-8222-222222222222",
  "scope": "unstaged",
  "base_ref": null,
  "snapshot_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "captured_at": "2026-11-28T10:00:01+00:00",
  "limits": {"max_files":20,"max_file_bytes":524288,"max_context_bytes":204800},
  "limitations": [],
  "untracked": ["new helper.py"],
  "files": [{
    "path": "sample.py",
    "old_path": null,
    "status": "M",
    "additions": 1,
    "deletions": 1,
    "hunks": [{"old_start":1,"old_count":1,"new_start":1,"new_count":1}],
    "skip_reason": null,
    "target_hash": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  }]
}
```

`base_ref` is the observed HEAD revision, or null for an unborn repository. `snapshot_hash` covers scope/base/change content and is comparable across change/diff requests when the inputs are unchanged. `captured_at` records each collection time; snapshots are not retained. `target_hash` identifies one file-change snapshot. Common statuses include A/M/D/R/T/U and `?` for explicitly selected untracked files. Skipped files include `skip_reason`, and scope-level omissions appear in `limitations`.

### GET /api/v1/repositories/{repository_id}/diff

Authenticated; same parameters plus the optional `snapshot_hash` precondition. No body. Returns **200** with the same envelope and metadata, plus each file's `before`, `after`, unified display `diff`, `added_lines`, and `removed_lines`.

Example additional fields on `files[0]`:

```json
{
  "before": "value = 1\n",
  "after": "value = 2\n",
  "diff": "--- sample.py\n+++ sample.py\n@@ -1 +1 @@\n-value = 1\n+value = 2",
  "added_lines": [1],
  "removed_lines": [1]
}
```

```sh
curl --fail-with-body --header @"$api_auth_file" \
  "$api_base/repositories/$api_repo_id/diff?scope=staged"
```

Untracked opt-in, with a filename containing spaces:

```sh
curl --fail-with-body --get --header @"$api_auth_file" \
  --data-urlencode 'scope=untracked' --data-urlencode 'path=new helper.py' \
  "$api_base/repositories/$api_repo_id/diff"
```

Repeat `--data-urlencode 'path=another.py'` for additional selected files. Passing `scope=untracked` with no paths, or passing paths with staged/unstaged, returns 400 `INVALID_SELECTION`. To preserve a previous list/diff relationship, send its real `snapshot_hash`; on conflict, refresh rather than navigating from stale data.

Hunk positions and added/removed lines are one-based in their respective snapshots. A zero line count denotes no lines on that side; deleted coordinates do not identify a current-file location. Source is plain untrusted data and must be escaped when rendered. Binary, unsupported, conflicted, excluded, symbolic-link, oversized, and non-UTF-8-name content is skipped/disclosed. Non-UTF-8 names use an escaped display spelling and must not become navigation links.

## Errors and resource limits

Error responses use an appropriate HTTP status and this stable envelope:

```json
{
  "error": {
    "code": "REPOSITORY_NOT_FOUND",
    "message": "Repository registration not found.",
    "request_id": "server-generated-uuid"
  }
}
```

`X-Request-ID` matches the envelope; caller-provided IDs are not trusted. Responses use `Cache-Control: no-store`. Validation/failure responses do not echo submitted credentials, request bodies, arbitrary exception text, or tracebacks.

| Status | Common codes | Client action |
| --- | --- | --- |
| 400 | `INVALID_ROOT`, `UNSAFE_ROOT`, `INVALID_PATH`, `UNSAFE_PATH`, `INVALID_SELECTION`, `NOT_A_REPOSITORY`, `SELECT_REPOSITORY_ROOT` | Correct the explicit path/root/scope selection. |
| 400 | `INVALID_HOST`, `INVALID_HEADERS`, `INVALID_QUERY`, `CREDENTIALS_IN_URL` | Correct transport/headers; keep credentials out of URLs. |
| 401 | `UNAUTHENTICATED` | Read the correct local token or sign in again. |
| 403 | `ORIGIN_REJECTED`, `ORIGIN_REQUIRED`, `CSRF_REJECTED` | Use the configured origin and appropriate browser proof. |
| 404 | `REPOSITORY_NOT_FOUND`, `NOT_FOUND` | Refresh registrations or correct the endpoint. |
| 405 | `METHOD_NOT_ALLOWED` | Use the documented method. |
| 408 | `REQUEST_TIMEOUT` | Request body did not arrive within the receive deadline. |
| 409 | `REPOSITORY_ALREADY_REGISTERED`, `REPOSITORY_LIMIT` | Use an existing ID or remove unused registrations. |
| 409 | `REPOSITORY_UNAVAILABLE`, `REPOSITORY_IDENTITY_CHANGED` | Restore the expected directory or explicitly remove/re-register it. |
| 409 | `SNAPSHOT_CHANGED`, `BUSY` | Refresh or retry after the active inspection finishes. |
| 409 | `SHUTDOWN_UNAVAILABLE` | This embedded instance has no lifecycle callback. |
| 413 | `REQUEST_TOO_LARGE`, `LIMIT_EXCEEDED`, `RESPONSE_TOO_LARGE` | Reduce input/selection/context limits. |
| 422 | `VALIDATION_ERROR` | Correct types, required fields, enum values, UUID/hash syntax, or numeric bounds. |
| 429 | `SESSION_LIMIT` | Sign out or wait for expiry. |
| 500 | `INTERNAL_ERROR` | Use the request ID and local diagnostics; no successful result is implied. |
| 503 | `DATABASE_ERROR`, `DATABASE_CORRUPT`, `DATABASE_SCHEMA_ERROR`, `DATABASE_IDENTITY_ERROR`, `DATABASE_VERSION_UNSUPPORTED`, `DATABASE_UNAVAILABLE` | Preserve state and follow database recovery instructions. Startup failures may prevent any listener from becoming ready. |
| 503 | `GIT_UNAVAILABLE`, `GIT_TIMEOUT`, `GIT_ERROR` | Resolve Git availability/repository permissions before retrying. |

Limits: 64 KiB request body with a five-second receive deadline; one Uvicorn worker, concurrency limit 64, incomplete-header limit 16 KiB. Registration defaults: 20 Python files, 512 KiB per file, 200 KiB combined old/new source. Up to 1,000 changed entries are accepted per scope; larger Git metadata/output is rejected. Untracked candidates are listed up to 1,000 with a visible limit notice. Encoded change/diff responses are capped at 4 MiB; skipped content is disclosed rather than silently presented as analysed.

Git commands have a 15-second timeout. Missing local objects in a partial clone are not fetched automatically; inspection may fail or skip files until those objects are available locally. CLI service/schema requests use a two-second socket timeout and 1 MiB response limit; repository Git operations use 30 seconds and change/diff responses permit 4 MiB. A client timeout does not guarantee that server-side registration or a read was cancelled: list registrations after an ambiguous registration timeout. Read workers retain their slot until completion even if their caller disconnects.

## Persistence, backup, and scope

Registrations, canonical paths/filesystem identities, display names, exclusions/limits, and the shared active selection persist in private SQLite state. No source files, diffs, or prompts are stored by this checkpoint. The database and automatic/manual backups can contain local paths; protect and delete those copies deliberately.

There is no backup HTTP endpoint. With the service stopped, `codetrace-server backup --data-dir <directory>` creates a private consistent SQLite backup. See [database operations](database.md) for migrations and recovery. Removing a registration never deletes its on-disk repository; removing service state/backups is separate local administration.

Review jobs, findings, feedback, models, provenance, and evaluation endpoints are not implemented yet. The dashboard and HTTP extension are implemented through 3B; both inspect the same explicitly registered repository IDs and snapshot fingerprints.

## Editor client behaviour (3B)

The extension uses existing GET operations only: health/version, detailed status/instance/capabilities, paginated registrations, repository detail, changes, and diff. It matches the canonical workspace root and does not issue registration, selection, deletion, or shutdown mutations. Dashboard active selection and editor workspace selection can differ while inspection always targets an explicit repository ID.

Configure `codetrace.serviceUrl` with the exact origin and `codetrace.tokenFile` with the absolute credential-file path. Requests have a 30-second deadline and a 4 MiB response cap, do not follow redirects, and do not use environment proxies. The client verifies API 1 with repository/change capabilities, rejects a changed service instance until explicit reconnect, and sends the metadata fingerprint as `snapshot_hash` when opening tracked source. Untracked source is selected through the existing repeated `path` parameter.

Client-side diagnostics such as `INVALID_SERVICE_URL`, `TOKEN_FILE_UNAVAILABLE`, `API_VERSION_UNSUPPORTED`, `REPOSITORY_NOT_REGISTERED`, `SERVICE_RESTARTED`, `WORKSPACE_CHANGED`, `REQUEST_TIMEOUT`, and `INVALID_API_RESPONSE` are local extension errors, not additional HTTP endpoints/statuses. Backend error messages are mapped to safe client guidance rather than echoed with arbitrary response text. See the [3B walkthrough](stage-3b.md) for connection and recovery checks.
