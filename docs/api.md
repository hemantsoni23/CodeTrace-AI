# CodeTrace API reference

This document covers every HTTP endpoint implemented in the **1.0.0 local MVP**, including addresses, authentication, request bodies, query parameters, responses, and errors. There are 58 API operations, including persistent evaluations, history, run comparison, feedback, retention, local-model readiness, saved-file indexing, search, checked source, context preview, source labels and hook-example inspection. Dashboard, VS Code, and CLI use the same backend. Example IDs, timestamps, and fingerprints are illustrative; use values returned by your running service.

## Connection and setup

| Item | Value |
| --- | --- |
| Default origin | `http://127.0.0.1:8765` |
| API base address | `http://127.0.0.1:8765/api/v1` |
| API version | `1` |
| Service version | `1.0.0` |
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

Use `Authorization: Bearer <local access token>`. The token is stored in `access.token` inside the selected private data directory. The CLI reads it automatically; the extension reads its configured private Token File and sends bearer-authenticated read and explicit review-action requests to the exact loopback Service URL. In an API tool, use a local secret variable and avoid exporting a collection with a real token.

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
| POST | `/api/v1/providers/local-model/inspect` | 200 | Inspect explicit local runtime/model readiness without repository code. |
| POST | `/api/v1/reviews` | 202 | Capture a scope and persist a queued deterministic review. |
| GET | `/api/v1/reviews/compare` | 200 | Compare two completed saved runs from one repository registration. |
| GET | `/api/v1/evaluation-datasets` | 200 | List currently installed bundled dataset metadata. |
| GET | `/api/v1/evaluation-datasets/{dataset_id}` | 200 | Inspect a source-free dataset manifest and labels. |
| POST | `/api/v1/evaluations` | 202 | Pin a bundled dataset and enqueue an evaluation. |
| GET | `/api/v1/evaluations` | 200 | Filter/page persistent evaluation summaries. |
| GET | `/api/v1/evaluations/{evaluation_id}` | 200 | Inspect original manifest, progress, status and saved report. |
| GET | `/api/v1/evaluations/compare` | 200 | Compare retained reports/current judgments with explicit input/scoring limits. |
| POST | `/api/v1/evaluations/{evaluation_id}/cancel` | 200 | Request durable cooperative cancellation. |
| POST | `/api/v1/evaluations/{evaluation_id}/retry` | 202 | Create a linked evaluation against the same dataset hash. |
| DELETE | `/api/v1/evaluations/{evaluation_id}` | 200 | Delete a terminal evaluation and collect an unused manifest. |
| GET | `/api/v1/evaluations/{evaluation_id}/cases/{case_id}/evidence` | 200 | Explicitly inspect the exact installed synthetic source. |
| PUT | `/api/v1/evaluations/{evaluation_id}/cases/{case_id}/judgment` | 200 | Replace one case judgment with revision checking. |
| DELETE | `/api/v1/evaluations/{evaluation_id}/cases/{case_id}/judgment` | 200 | Clear a judgment with revision checking. |
| GET | `/api/v1/jobs` | 200 | Paginated job metadata, optionally filtered. |
| DELETE | `/api/v1/jobs` | 200 | Clear finished history globally or for one repository. |
| DELETE | `/api/v1/jobs/{job_id}` | 200 | Delete one finished review and dependent data. |
| GET | `/api/v1/jobs/{job_id}/feedback` | 200 | Read explicit finding ratings. |
| PUT | `/api/v1/jobs/{job_id}/findings/{finding_id}/feedback` | 200 | Set one finding's usefulness rating. |
| GET | `/api/v1/history/retention` | 200 | Read the global retention policy. |
| PUT | `/api/v1/history/retention` | 200 | Replace the global opt-in retention policy. |
| POST | `/api/v1/history/prune` | 200 | Apply the saved terminal-only policy now. |
| GET | `/api/v1/jobs/{job_id}` | 200 | Detailed job and any completed findings. |
| POST | `/api/v1/jobs/{job_id}/cancel` | 200 | Request cooperative cancellation. |
| POST | `/api/v1/jobs/{job_id}/retry` | 202 | Submit a linked retry with fresh saved inputs. |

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
  "service_version": "0.17.0",
  "instance_id": "11111111-1111-4111-8111-111111111111",
  "uptime_seconds": 42,
  "capabilities": ["comparison", "adapter_inspection", "provenance", "context", "search", "indexing", "local_model", "service", "sessions", "repositories", "changes", "reviews", "jobs", "history", "feedback", "retention"],
  "database": "ready",
  "schema_version": 7,
  "registered_repositories": 1,
  "model": "not_configured",
  "review_worker": "idle"
}
```

Database failures return a safe 503 error. `review_worker` is `idle`, `running`, or `unavailable` for the shared review/index worker; worker failure is disclosed in authenticated status while public health remains HTTP readiness. Uptime and instance ID change on restart. Public health remains deliberately minimal.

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

Response, **200**: `{"status":"stopping"}`. The service requests shutdown after sending the acknowledgement. It signals active review work at a cooperative boundary, marks it interrupted unless user cancellation already won, and preserves queued work. The CLI waits up to 30 seconds for the listener to close. In-flight read-only inspection may finish during process cleanup. The CLI `stop` command also waits for the listener to close; the HTTP acknowledgement itself is not a promise that the process has already exited. Embedded instances without a shutdown callback return 409 `SHUTDOWN_UNAVAILABLE`.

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

Git commands have a 15-second timeout. Missing local objects in a partial clone are not fetched automatically; inspection may fail or skip files until those objects are available locally. CLI service/schema requests use a two-second socket timeout and 1 MiB response limit; repository/review submission and retry operations use 30 seconds; change/diff/job responses permit 4 MiB. A client timeout does not guarantee that server-side registration or a read was cancelled: list registrations after an ambiguous registration timeout. Read workers retain their slot until completion even if their caller disconnects.

## Persistence, backup, and scope

Registrations, canonical paths/filesystem identities, display names, exclusions/limits, and the shared active selection persist in private SQLite state. Jobs/findings are now stored as metadata/static finding text; full source files, diffs, prompts, and raw exceptions are not retained. The database and automatic/manual backups can contain local paths; protect and delete those copies deliberately.

There is no backup HTTP endpoint. With the service stopped, `codetrace-server backup --data-dir <directory>` creates a private consistent SQLite backup. See [database operations](database.md) for migrations and recovery. Removing a registration never deletes its on-disk repository; removing service state/backups is separate local administration.

Review-job submission/status/cancel/retry and persisted deterministic findings are implemented in 4A. Feedback, models and dashboard/editor review controls are implemented below; provenance labels and comparison are implemented below; offline and persistent evaluation workflows are documented below. Both inspection clients still use the same repository IDs and snapshot fingerprints.

## Editor client behaviour (3B)

The extension uses existing GET operations only: health/version, detailed status/instance/capabilities, paginated registrations, repository detail, changes, and diff. It matches the canonical workspace root and does not issue registration, selection, deletion, or shutdown mutations. Dashboard active selection and editor workspace selection can differ while inspection always targets an explicit repository ID.

Configure `codetrace.serviceUrl` with the exact origin and `codetrace.tokenFile` with the absolute credential-file path. Requests have a 30-second deadline and a 4 MiB response cap, do not follow redirects, and do not use environment proxies. The client verifies API 1 with repository/change capabilities, rejects a changed service instance until explicit reconnect, and sends the metadata fingerprint as `snapshot_hash` when opening tracked source. Untracked source is selected through the existing repeated `path` parameter.

Client-side diagnostics such as `INVALID_SERVICE_URL`, `TOKEN_FILE_UNAVAILABLE`, `API_VERSION_UNSUPPORTED`, `REPOSITORY_NOT_REGISTERED`, `SERVICE_RESTARTED`, `WORKSPACE_CHANGED`, `REQUEST_TIMEOUT`, and `INVALID_API_RESPONSE` are local extension errors, not additional HTTP endpoints/statuses. Backend error messages are mapped to safe client guidance rather than echoed with arbitrary response text. See the [3B walkthrough](stage-3b.md) for connection and recovery checks.

## Review-job endpoints (4A)

All addresses use the same configured loopback origin and existing authentication. Submission, cancel, and retry are authenticated mutations: cookie clients need expected Origin plus `X-CSRF-Token`; bearer clients can omit Origin. `{job_id}` is a UUID returned by submission. Status and stage are separate. Full source is collected transiently, never included in the job payload or retained in job storage.

### POST /api/v1/reviews

**Address:** `http://127.0.0.1:8765/api/v1/reviews`.

Body:

```json
{
  "repository_id": "11111111-1111-4111-8111-111111111111",
  "scope": "unstaged",
  "paths": [],
  "snapshot_hash": null
}
```

| Field/header | Contract |
| --- | --- |
| `repository_id` | Required registered UUID; the canonical root/identity is revalidated. |
| `scope` | `staged`, `unstaged` (default), or `untracked`. A combined scope is unsupported. |
| `paths` | Default `[]`; 1–20 distinct relative paths are required only for untracked. Each path is 1–4096 characters; total request body limit still applies. Paths are normalized by sorting for idempotency comparison. |
| `snapshot_hash` | Optional/null 64-character lowercase hexadecimal fingerprint. If supplied and no longer current, submission returns 409 rather than creating a job. Otherwise the backend captures the current fingerprint. |
| `Idempotency-Key` | Optional header, 8–128 ASCII letters/digits/underscore/hyphen. Duplicate headers are rejected. The key is not authentication proof. |

Unknown body fields, unsupported providers, invalid UUIDs/hashes, and duplicate paths return 422. Invalid scope/path selection returns 400; a missing registration returns 404; changed identity, stale inputs, or occupied reader can return 409. Queue/storage caps return 409 `QUEUE_FULL`/`JOB_LIMIT`. Submission during shutdown returns 503 `SERVICE_STOPPING`. Omitting provider defaults to deterministic PY001. Optional local-model and context fields are documented below.

```sh
curl --fail-with-body --request POST --header @"$api_auth_file" \
  --header 'Content-Type: application/json' --header 'Idempotency-Key: demo-review-001' \
  --data '{"repository_id":"11111111-1111-4111-8111-111111111111","scope":"unstaged"}' \
  "$api_base/reviews"
```

Replace the illustrative UUID with a real registration. Success is **202**, with the detailed job shape below and usually `status: "queued"`, `stage: null`, `result: null`. The queued row is committed before dispatch; work may advance before a response is read. A disconnected client does not cancel a persisted job.

Keys are hashed in SQLite and bound to the normalized request body plus any retry parent. Reusing the same key/body returns the original job ID and original fingerprint, including after disk changes or service restart. A different body returns 409 `IDEMPOTENCY_CONFLICT`. Use a new key for a new review. Keys live as long as their jobs; registration/history deletion removes that replay record. Without a key, repeated submissions create separate jobs. The CLI supplies a fresh key unless one is explicitly provided.

### GET /api/v1/jobs

**Address:** `http://127.0.0.1:8765/api/v1/jobs`. Authenticated read; no body.

| Query | Contract |
| --- | --- |
| `limit` | Default 20; 1–50. |
| `offset` | Default 0; 0–100000. |
| `repository_id` | Optional UUID filter; an unknown UUID returns an empty page. |
| `status` | Optional `queued`, `running`, `completed`, `failed`, `cancelled`, or `interrupted`. |

```sh
curl --fail-with-body --header @"$api_auth_file" "$api_base/jobs?status=completed&limit=10"
```

Success is **200**: `{"items":[<job metadata>],"total":1,"limit":10,"offset":0}`. Order is newest `created_at`, then ID, descending. Items omit `result`; request the individual job to retrieve findings. Invalid filters/limits return 422; encoded pages over 4 MiB return 413 `RESPONSE_TOO_LARGE` with guidance to reduce page size. This is operational job listing; richer review history/retention controls follow later.

### GET /api/v1/jobs/{job_id}

**Address:** `http://127.0.0.1:8765/api/v1/jobs/{job_id}`. Authenticated read; no body/query. Missing IDs return 404 `JOB_NOT_FOUND`; malformed UUIDs return 422.

```sh
job_id='<returned job UUID>'
curl --fail-with-body --header @"$api_auth_file" "$api_base/jobs/$job_id"
```

Success **200**, representative completed shape:

```json
{
  "id": "22222222-2222-4222-8222-222222222222",
  "repository_id": "11111111-1111-4111-8111-111111111111",
  "kind": "review",
  "status": "completed",
  "stage": null,
  "scope": "unstaged",
  "paths": [],
  "snapshot_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "base_ref": null,
  "limits": {"max_files": 20, "max_file_bytes": 524288, "max_context_bytes": 204800},
  "exclusions": [],
  "retry_of": null,
  "cancel_requested": false,
  "created_at": "2026-11-29T06:00:00+00:00",
  "started_at": "2026-11-29T06:00:00+00:00",
  "finished_at": "2026-11-29T06:00:01+00:00",
  "error_code": null,
  "error_message": null,
  "result": {
    "provider": "deterministic",
    "rule_ids": ["PY001"],
    "summary": "1 warning(s) from PY001; review the evidence.",
    "files_considered": 1,
    "files_analyzed": 1,
    "checks_run": 1,
    "skipped": [],
    "limitations": ["PY001 is a narrow review warning, not proof of a runtime bug."],
    "stale_at_completion": false,
    "stale_checked_at": "2026-11-29T06:00:01+00:00",
    "findings": [{
      "id": "33333333-3333-4333-8333-333333333333",
      "fingerprint": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "rule_id": "PY001",
      "rule_version": 1,
      "category": "correctness",
      "severity": "warning",
      "title": "New bare exception handler silently ignores errors",
      "description": "A changed bare handler only passes. Review whether suppression is intentional.",
      "path": "quantities.py",
      "side": "after",
      "line_start": 4,
      "line_end": 5,
      "snapshot_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "location_status": "validated",
      "evidence": "AST pattern: bare except handler with a single pass statement on changed after-side lines. Source text is not retained.",
      "suggested_action": "Catch specific expected exceptions and handle or re-raise them; document any intentional suppression.",
      "source_attribution": "unknown"
    }]
  }
}
```

`started_at`/`finished_at` are null until applicable. Queued/running jobs and unsuccessful terminal jobs have `result: null`; failed/interrupted jobs expose safe `error_code`/`error_message`. While running, `stage` is `collecting_context`, `running_checks`, or `validating`; terminal/queued stages are null. Cancellation can remain requested while a running Git command reaches a checkpoint. Results/findings are committed atomically; failures/cancellation retain no partial findings.

`checks_run` counts files on which PY001 ran after valid before/after parsing, not the number of bugs or exception handlers. Skips include unsupported/excluded/deleted-only input, parse/bounds failures, and a reached finding cap. A completed job with zero checks explicitly says **No checks ran for this snapshot**. Zero findings means **No findings from the checks that ran**, not a safety guarantee.

`stale_at_completion` is true/false for the finish-time fingerprint recheck, or null if it was unavailable. It is not live freshness after completion. To compare later, request current metadata for the same repository/scope/paths and compare its hash. Findings reference the analyzed after-side snapshot, with validated paths/ranges and static explanatory text; source attribution stays unknown. PY001 uses conservative scoped baseline counts, so moves/renames/replacements may be missed or misclassified.

### POST /api/v1/jobs/{job_id}/cancel

**Address:** `http://127.0.0.1:8765/api/v1/jobs/{job_id}/cancel`. Authenticated mutation; no body.

```sh
curl --fail-with-body --request POST --header @"$api_auth_file" "$api_base/jobs/$job_id/cancel"
```

Success is **200** with the detailed job. Queued work becomes `cancelled` immediately with `cancel_requested: true`. Running work records the request and checks it between Git commands/files and during AST traversal; an active Git command can take its existing timeout. The final transaction makes an accepted pending cancellation win over completion. Terminal jobs are returned unchanged; cancelling a completed review does not erase its results. Repeated cancellation is idempotent. Missing/invalid IDs return 404/422.

### POST /api/v1/jobs/{job_id}/retry

**Address:** `http://127.0.0.1:8765/api/v1/jobs/{job_id}/retry`. Authenticated mutation; no body. Optional `Idempotency-Key` follows submission's constraints and replay rules.

```sh
curl --fail-with-body --request POST --header @"$api_auth_file" \
  --header 'Idempotency-Key: retry-review-001' "$api_base/jobs/$job_id/retry"
```

Success is **202** with a new job ID and `retry_of` set to the parent. Only failed/cancelled/interrupted parents are eligible; others return 409 `JOB_NOT_RETRYABLE`. Retry captures **fresh saved inputs** using the parent's repository, scope, and untracked paths; it preserves the parent and does not silently claim to re-run identical bytes. Registration, identity, reader, queue, storage, and idempotency errors match submission. Missing/invalid IDs return 404/422.

### Recovery, bounds, and deletion

One worker handles reviews across repositories. At restart, queued jobs resume with their captured fingerprint; formerly running jobs become `interrupted`, or `cancelled` if user cancellation was persisted. Graceful stop interrupts active work and preserves queued work. Completed findings survive restart with their IDs unchanged. No abandoned running job is silently retried.

Caps: 100 queued/running jobs, 1,000 retained jobs, 100 findings/job, and 50,000 visited AST nodes per parsed side, in addition to repository/request/response limits. Parsing itself is not OS-resource-isolated. Review storage contains scope/paths/settings/hashes, stage/status/timestamps, safe errors, static finding metadata, and skips/limitations, not full source or diffs. Removing a registration cascades its jobs/findings and clears its active selection; files remain. Backups can retain old metadata until separately removed. Richer retention/deletion controls arrive later.


## Shared review client flow (4B)

Both interfaces use the same job/finding UUIDs. Submit `POST /reviews` with a fresh `Idempotency-Key` for each intentional run; repeat the same key/body only to recover an ambiguous attempt. Poll `GET /jobs/{id}` once per second while queued/running. List recent jobs with `GET /jobs?repository_id=UUID&limit=20`. Cancel or explicitly retry with the operations above. Closing/signing out of a client does not cancel backend work.

The dashboard's `http://127.0.0.1:8765/#review=JOB_UUID` is a UI link, not an API route, and contains no credential. It restores the local session or asks for sign-in, resolves that run's repository, and opens its detail. VS Code's Open Review by ID requires the run to belong to its exact registered workspace. Service restart preserves completed results but requires a new browser session and editor reconnect.

To open evidence, fetch the detailed completed job and choose one of its finding IDs. Request `GET /repositories/{repository_id}/diff` using that job's `scope` and `snapshot_hash`. For untracked jobs, repeat `path` for **every** stored selected path, not just the finding's path. Validate repository/scope/hash, membership, after-side location, line bounds, and added-line overlap before navigation. A 409 `SNAPSHOT_CHANGED` means evidence is stale: retain historical finding metadata and offer a new review. Full source/diffs are not stored, so original evidence cannot be recovered from changed files. Finish-time staleness is a historical check; opening evidence checks again.

4B clients display the latest 20 jobs per repository plus open-by-ID. Rich filtered/paginated history, feedback, and per-run deletion controls remain 4C. See the [4B walkthrough](stage-4b.md).

## History and feedback (4C)

Backend 0.6.0 uses API 1/schema 3. Existing schema-1/2 databases are backed up privately before transactional migration. Automatic retention is disabled on upgrade. These seven operations bring the API to **27 operations**; all use the existing bearer or cookie/Origin/CSRF rules. History reads never collect repository source.

### GET /api/v1/jobs/{job_id}/feedback

Returns `{"job_id":"11111111-1111-4111-8111-111111111111","items":[]}` for an unrated existing job. Each item has `finding_id`, `rating`, and ISO `updated_at`. At most 100 finding ratings exist per job. Missing/deleted jobs return 404 `JOB_NOT_FOUND`.

### PUT /api/v1/jobs/{job_id}/findings/{finding_id}/feedback

Upserts one explicit usefulness rating. The finding must belong to the named job; otherwise 404 `FINDING_NOT_FOUND`. Invalid ratings, free-text fields, or extra fields return 422. Body:

```json
{"rating":"useful"}
```

Allowed values: `useful`, `not_useful`, `unresolved`. No row means not rated; unresolved is an explicit choice. Returns 200:

```json
{"rating":"useful","finding_id":"22222222-2222-4222-8222-222222222222","updated_at":"2026-11-29T12:00:00Z"}
```

One rating per finding, with last successful write winning. Ratings are separate from the immutable original review result and are not evaluation ground truth. Fetch feedback again after another client writes; no live collaboration stream exists.

### DELETE /api/v1/jobs/{job_id}

Deletes one finished job, cascading its findings, feedback and idempotency key. Retry children survive with `retry_of: null`. Queued/running jobs return 409 `JOB_ACTIVE`; cancel and wait before deletion. Missing jobs return 404 `JOB_NOT_FOUND`. No body. Returns 200:

```json
{"deleted_jobs":1,"pending_jobs":0}
```

`pending_jobs` counts globally for a single-job deletion. Registration/source/Git files are unaffected. Deleted-key replay can submit a new run; there is no permanent idempotency tombstone. Deletion is not undoable through the application, and independent backups/open documents are unaffected.

### DELETE /api/v1/jobs

Clear **finished** history. Optional `repository_id=UUID` limits deletion to that registration; omit it to clear finished history across all repositories. No body. Returns 200 with the same deletion/count shape; `pending_jobs` counts only the requested scope. Queued/running jobs are preserved. Empty/missing scopes return zero deleted jobs. Status, scope and date list filters do not narrow this deletion operation. Clients must disclose the deletion scope explicitly.

### GET /api/v1/history/retention

Returns the global policy (200). Default:

```json
{"max_age_days":null,"max_terminal_jobs":null}
```

Both null disables automatic pruning. Metadata, static findings/locations, paths/hashes, skips/errors, timestamps, relationships and explicit ratings are retained locally; full source/diff/prompt is not. PY001 text does not quote source. Independent backups can retain deleted history.

### PUT /api/v1/history/retention

Full replacement; **both fields are required**. Body:

```json
{"max_age_days":30,"max_terminal_jobs":100}
```

`max_age_days`: null or strict integer 1–3650. `max_terminal_jobs`: null or strict integer 1–1000. No booleans or extra fields. Returns the saved policy (200), or 422. Enabling either limit authorises automatic deletion across **all** registered repositories. Saving does not synchronously prune; the worker applies it at startup and roughly every 60 seconds between jobs. Long jobs/reader commands can delay maintenance; when the service is stopped, no pruning occurs. Both null disables future pruning and cannot restore deleted rows.

Pruning considers only terminal jobs, ordered by finish time (created time fallback), then creation time and ID, newest first. Delete the union of jobs older than the age cutoff and jobs beyond the newest count limit. Queued/running jobs never expire automatically. The 1,000-total-job capacity still applies; choose a count limit below 1,000 to leave submission headroom. Unexpired jobs can still fill the hard cap, returning `JOB_LIMIT` until finished history is deleted/pruned.

### POST /api/v1/history/prune

Apply the **saved** global policy immediately, with no body. Returns 200 deletion/count result with global pending count. Disabled policy deletes nothing. Uses the same terminal-only selection/cascades as periodic maintenance. Authentication/CSRF is required even when no records match.

Additional `GET /jobs` filters: `scope=staged|unstaged|untracked`, `created_from` (inclusive) and `created_before` (exclusive). Timestamps must include a timezone, are normalised to UTC, and the lower bound must precede the upper bound (422 otherwise). Filters combine with existing `repository_id` and `status`; `limit` 1–50 and `offset` 0–100000 remain unchanged. Pages are newest first and each response's total/items share a transaction snapshot. Changes between requests can shift offset pages; refresh to see the latest state.

Example CLI equivalents (the CLI reads the local credential privately):

```sh
backend/.venv/bin/codetrace-server jobs list --repository-id "$repo_id" --scope unstaged --status completed --limit 20 --offset 0 --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server jobs show-feedback "$job_id" --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server jobs feedback "$job_id" "$finding_id" --rating useful --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server jobs delete "$job_id" --yes --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history retention --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history configure --max-age-days 30 --max-terminal-jobs 100 --yes --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history prune --yes --data-dir /tmp/codetrace-stage4c
backend/.venv/bin/codetrace-server history clear --repository-id "$repo_id" --yes --data-dir /tmp/codetrace-stage4c
```

Omitting `--repository-id` on `history clear` clears finished history globally. `history configure --yes` with no limits disables automatic retention. CLI deletion/pruning/configuration requires `--yes`; UI clients show a confirmation with scope, pending-job and backup semantics. Use a disposable demo for destructive tests.

## Optional local-model review (Stage 5)

Backend 0.7.0/API 1/schema 4 adds one operation (**28 total**) and optional provider fields on review submission. The schema migration only adds provider/options/waiting-state columns and preserves prior job/finding/rating/retry/key data. Deterministic request identity remains compatible with existing idempotency rows.

### POST /api/v1/providers/local-model/inspect

Authenticated write proof is required, including Origin/CSRF for browser cookies. This readiness call sends no repository source. Body:

```json
{"runtime_url":"http://127.0.0.1:11434","model":null,"local_only":true}
```

`runtime_url` defaults to the shown origin and must be an exact `http://127.0.0.1:PORT`, with port 1024–65535, no path/slash/query/credentials/alias. `model` is optional/null or an exact installed tag (1–128 ASCII name characters: letters/digits initially, then letters/digits/underscore/dot/slash/colon/plus/hyphen). `local_only` is required and must be literal boolean true; it confirms that the caller configured/trusts the runtime with cloud features disabled. It is not process attestation.

The adapter requests Ollama `/api/version`, `/api/tags`, and `/api/show` for a selected supported model. It returns only supported GGUF entries with positive size and a reported SHA-256 digest, excluding cloud-named and remote metadata. No model is pulled or loaded by this readiness call. Response (200; values illustrative):

```json
{
  "provider":"local_model",
  "state":"model_not_selected",
  "runtime_url":"http://127.0.0.1:11434",
  "runtime_version":"runtime-reported-version",
  "selected_model":null,
  "models":[{"name":"installed-model:tag","digest":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size_bytes":1024}]
}
```

`state` is `model_not_selected`, `model_missing`, or `ready`. Ready means reported installed/local metadata was accepted, not that the model has completed generation, fits available memory, or produces useful output. A selected unsupported/filtered entry is missing. Selected model metadata reporting a remote origin returns MODEL_NOT_LOCAL. Version/model tags are recorded as reported, not independently attested. A tag may change after readiness.

The readiness deadline is 10 seconds overall, with 5-second request deadlines. There are at most 200 model rows and 128 KiB per runtime response. Redirects are rejected, environment proxies are disabled, and non-JSON/content-encoded responses are rejected. Runtime errors are mapped to safe codes; raw bodies are not forwarded/logged. This endpoint never forwards CodeTrace credentials to the runtime.

### Provider fields on POST /api/v1/reviews

Existing clients can omit both new fields and remain deterministic. Model submission example:

```json
{
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "scope":"unstaged",
  "paths":[],
  "snapshot_hash":null,
  "provider":"local_model",
  "local_model":{
    "runtime_url":"http://127.0.0.1:11434",
    "model":"installed-model:tag",
    "local_only":true,
    "timeout_seconds":90,
    "max_context_bytes":8192
  }
}
```

`provider`: `deterministic` (default) or `local_model`. Local-model mode requires its options; deterministic mode rejects non-null model options. The same origin/name/confirmation rules apply. `timeout_seconds` is a strict integer 5–120 (default 90); `max_context_bytes` is a strict integer 1024–16384 (default 8192). Invalid combinations/booleans/extra fields return 422. Scope/paths/hash/idempotency behavior and 202 queued response remain unchanged. Readiness is checked during execution; an accepted job can subsequently fail with a persisted safe error.

Job summaries/details now expose `provider` and `local_model` configuration. API stages add `waiting_for_model`. Model results disclose `provider`, `model`, readiness-reported `model_digest` and `runtime_version`, `context_scope` (`changed_lines`), `context_bytes`, `attempts`, `latency_ms`, and optional `prompt_tokens`/`completion_tokens`. Counters come only from the final valid runtime answer; absent/invalid counters are null, not estimated. Retries can consume additional unreported tokens. Provider latency excludes snapshot/context collection. Legacy deterministic results receive compatible metadata defaults; their original stored result text remains intact.

The adapter sends bounded numbered after-side changed-line excerpts plus bounded before-side context, using non-streaming schema-constrained chat, no tools, a fixed prompt, and no provider fallback. It requests a 32,768-token context window and at most 4,096 generated tokens; these runtime options are not a tokenizer/quality guarantee. Per-file skips/truncation are visible. No evidence means an explicit no-checks result without invoking the runtime.

A strict structured answer can contain up to 20 candidate findings. Each candidate must use a supplied path, one-based after-side range entirely present in the supplied context, and overlap an added line. Category is correctness/security/performance/maintainability; severity warning/info. Title is 1–160 characters; description and suggested action 1–1000 each. Invented/unlocated/unchanged-only candidates reject the whole answer. Findings are deduplicated and normalised as LLM001 with unknown source attribution and independently validated locations. This validates evidence location, not correctness.

One invalid-output retry is allowed within the same total deadline. It uses a fixed correction instruction without echoing the bad response. Network/runtime/protocol failures are not retried as model output. Raw responses/thinking/prompts are discarded, while validated finding text can quote source and is retained under the existing deletion/retention policy. Dedicated full source/diff snapshots are not stored. See [privacy](privacy.md).

| Code | Meaning |
| --- | --- |
| MODEL_RUNTIME_UNAVAILABLE | The exact local runtime is unreachable. |
| MODEL_RUNTIME_ERROR | HTTP error or redirect; raw runtime detail is discarded. |
| MODEL_RUNTIME_INVALID | Invalid JSON/metadata, encoded response, or size limit. |
| MODEL_NOT_AVAILABLE | Exact installed supported model is missing/unavailable; no download/substitution. |
| MODEL_NOT_LOCAL | Selected metadata does not identify a supported local GGUF model. |
| MODEL_TIMEOUT | Runtime/request or total readiness/model deadline expired. |
| MODEL_OUTPUT_INVALID | Incomplete, tool-using, schema-invalid or out-of-context answer after at most one retry. |

Worker errors persist on the job with no partial result; readiness HTTP errors use 409/502/503/504 as appropriate. Cancellation/shutdown stop CodeTrace's waiting task and close its connection; independent runtime computation may continue. Retry preserves provider options but captures fresh saved scope inputs. Completed job IDs/results/configuration survive restart.

The Python FixtureProvider is for tests only, labels output `fixture`/`test-fixture`, and is not a public submission mode. Stub-runtime tests do not demonstrate real-model quality. Dashboard and VS Code use this readiness operation for explicit model selection, then the existing review submission route. No new routes were needed for 5B. See the [5A contract walkthrough](stage-5a.md), [5B client walkthrough](stage-5b.md) and [real-model sample](model-verification.md).

## Saved Python indexing (6A)

Indexing is explicit and optional. It reads saved worktree files, independently of staged/unstaged review scopes, and never runs a model or repository code. Review endpoints and history remain compatible. The `indexing` capability is present in authenticated status. Eight new operations bring the API to 36 operations.

### POST /api/v1/repositories/{repository_id}/index

Create a durable index refresh for a registered root. Requires write authentication/CSRF and a JSON body, including `{}` to use defaults. Optional Idempotency-Key uses the same 8–128 ASCII letter/digit/underscore/hyphen syntax as reviews, but index keys have their own namespace. Reusing a key with another repository/options/retry parent returns 409 IDEMPOTENCY_CONFLICT. Same-key replay returns the original job rather than refreshing changed inputs.

```json
{
  "untracked_paths": ["new helper.py"],
  "limits": {
    "max_files": 1000,
    "max_file_bytes": 524288,
    "max_total_bytes": 16777216,
    "timeout_seconds": 60
  }
}
```

All fields are optional and extra fields are rejected. `untracked_paths` defaults to `[]`, accepts at most 20 unique, canonical repository-relative `.py` paths, and forbids absolute/traversal/Git-metadata paths. Entries must be non-ignored untracked files when validated, and are checked again during execution. Registration exclusions/privacy/generated-file rules apply to tracked and selected untracked paths. Unsupported UTF-8 Python filenames are omitted and counted in excluded_paths.

Limits are strict integers: `max_files` 1–5000 (default 1000), `max_file_bytes` 1024–2097152 (default 524288), `max_total_bytes` 1024–67108864 (default 16777216), `timeout_seconds` 5–120 (default 60). They are independent of review collection limits. Manifest/Git-output, extractor count/name/node and retained metadata bounds are fixed; see the [6A walkthrough](stage-6a.md).

Returns 202 IndexJob:

```json
{
  "id": "33333333-3333-4333-8333-333333333333",
  "repository_id": "11111111-1111-4111-8111-111111111111",
  "kind": "index",
  "status": "queued",
  "stage": null,
  "source": "saved_worktree",
  "options": {
    "untracked_paths": [],
    "limits": {"max_files": 1000, "max_file_bytes": 524288, "max_total_bytes": 16777216, "timeout_seconds": 60}
  },
  "exclusions": [],
  "processed_files": 0,
  "total_files": 0,
  "cancel_requested": false,
  "retry_of": null,
  "created_at": "2026-11-30T12:00:00Z",
  "started_at": null,
  "finished_at": null,
  "error_code": null,
  "error_message": null,
  "result": null
}
```

The example is a default-options job. Options and registration exclusions are captured; source is read when the job executes. A repository can have one pending index job. Both index and review jobs use one FIFO worker, with a combined maximum of 100 pending and 1000 total jobs. Queue saturation, capacity and an already-pending repository return 409 QUEUE_FULL/JOB_LIMIT/INDEX_BUSY. Invalid configuration is 422; unavailable/rebound roots fail with existing repository codes. No automatic request retry occurs.

### GET /api/v1/repositories/{repository_id}/index

Read authentication required. Returns current completed generation metadata and latest index job. No live filesystem scan occurs. Initial response:

```json
{
  "repository_id": "11111111-1111-4111-8111-111111111111",
  "source": "saved_worktree",
  "freshness": "not_checked",
  "indexed_at": null,
  "result": null,
  "latest_job": null
}
```

After a successful refresh, `result` is IndexResult and `indexed_at` is its publication timestamp. While a newer refresh is pending/failed/cancelled/interrupted, this result remains the previous successful generation. `latest_job` is independent and includes progress/failure information. Missing registration returns 404 REPOSITORY_NOT_FOUND. Index jobs are not returned from the review `/jobs` collection.

IndexResult records `generation_id` (successful job UUID), `snapshot_hash`, `extractor_version`, `files_considered`, `files_stored`, `files_parsed`, `files_reused`, `files_removed`, `files_skipped`, `parse_errors`, `files_omitted`, `excluded_paths`, `bytes_read`, aggregate `symbols`/`imports`/`references`, `partial`, and `limitations`.

`files_reused` counts content-hash/extractor-version cache hits, including cached parse errors. `files_parsed` counts actual parse attempts, not proofs of valid syntax. `files_stored` includes skipped/parse-error metadata; `files_removed` counts previously stored paths absent from this generation. A disk-deleted tracked file can instead become a skipped row with zero symbols. `bytes_read` counts first-pass source; validation reads it again. Omitted/skipped/parse-error/truncated files set `partial`. Candidate call relationships are syntactic and unresolved. Metadata ranges are historical and do not validate current source.

### GET /api/v1/repositories/{repository_id}/index/files

Read authentication required. Query: `limit` 1–100, default 50; `offset` 0–100000, default 0. Returns IndexedFilePage with `repository_id`, nullable `generation_id`, `items`, `total`, `limit` and `offset`. No index means an empty page, not an error. Results are sorted by relative path. Item fields: path, nullable SHA-256 content hash, extractor version, status (`indexed`, `parse_error`, `skipped`), byte/line counts, symbol/import/reference counts and file limitations. Full extraction arrays are omitted from this page. The existing 4 MiB response bound applies. Missing repository is 404.

### GET /api/v1/repositories/{repository_id}/index/file

Read authentication required. Required `path` query string, 1–4096 characters, is an exact lookup in the registered repository's retained metadata. It is not a disk-read or arbitrary source endpoint. Missing metadata returns 404 INDEX_FILE_NOT_FOUND. Response includes repository and generation identity plus the full bounded file metadata:

```json
{
  "repository_id": "11111111-1111-4111-8111-111111111111",
  "generation_id": "33333333-3333-4333-8333-333333333333",
  "path": "sample.py",
  "content_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "extractor_version": "python-3.13-ast-1",
  "status": "indexed",
  "byte_count": 43,
  "line_count": 2,
  "symbols_count": 1,
  "imports_count": 0,
  "references_count": 0,
  "limitations": [],
  "symbols": [{"name": "add", "qualified_name": "add", "parent": null, "kind": "function", "line_start": 1, "definition_line": 1, "line_end": 2}],
  "imports": [],
  "references": []
}
```

Definition kinds are function/async_function/class. Qualified names and parents identify lexical named containers; start includes decorators, definition_line identifies `def`/`class`, and end is the AST's inclusive end line. Imports contain module, optional imported name/alias, relative level, enclosing scope and range. References contain a bounded dotted name, enclosing scope, line and `relationship: syntactic_call_candidate`. No resolved target or dependency edge is asserted. No raw source, AST, literal values, defaults or docstrings are returned. Clients should verify generation/repository identity before pairing detail with a file page.

### GET /api/v1/index-jobs/{job_id}

Read authentication required. Returns IndexJob, or 404 INDEX_JOB_NOT_FOUND. Status uses queued/running/completed/failed/cancelled/interrupted. Running stages are scanning/parsing/validating. `processed_files` and `total_files` describe this job's selected prefix, not the whole repository. Completed means a generation was atomically published; inspect result.partial and limitations. Failed/cancelled/interrupted jobs have no result and never publish partial metadata.

Queued work survives restart and reads then-current saved files. Formerly running work becomes interrupted, or cancelled when a cancellation request was persisted. The current generation is independent of failed attempts. No filesystem watcher or automatic model context retrieval is enabled.

### POST /api/v1/index-jobs/{job_id}/cancel

Write authentication/CSRF required; no request body. Returns the current IndexJob. Queued jobs become cancelled immediately. Running jobs persist the request, signal cooperative cancellation and may briefly remain running. Terminal requests are idempotent. A cancellation that wins before publication prevents the new generation; a completed publication remains completed. Missing ID is 404. No previous generation is cleared.

### POST /api/v1/index-jobs/{job_id}/retry

Write authentication/CSRF required; no body; optional index Idempotency-Key. Only failed/cancelled/interrupted index jobs can be retried; otherwise 409 JOB_NOT_RETRYABLE. Returns 202 with a new queued IndexJob, original `retry_of` UUID and preserved options. Current registration exclusions are captured afresh, and current saved inputs are collected on execution. It never converts a review job or reopens a successful generation as new work. Missing parent is 404; shared capacity/INDEX_BUSY rules apply.

### DELETE /api/v1/repositories/{repository_id}/index

Write authentication/CSRF required; no body. Explicitly deletes this repository's file/symbol/import/candidate metadata, generation record and finished index job history, including index submission keys. Response IndexDeletion has `deleted_files` and `deleted_jobs`. Queued/running index jobs block clearing with 409 INDEX_BUSY; cancel and wait first. No generation/job data means zero counts. Missing repository is 404.

Review jobs/findings/ratings, repository registration, saved source and Git state remain. Review-history automatic retention does not prune index jobs; use this operation to reclaim index capacity. Removing a repository registration separately cascades both review and index metadata. Database backups remain independent.

Index failures use safe persisted codes: INDEX_INPUTS_CHANGED (manifest/hash changed), INDEX_TIMEOUT (cooperative deadline), INDEX_LIMIT (manifest/metadata bounds), INVALID_SELECTION (selected untracked file no longer available), existing repository/Git codes, or INDEX_FAILED for unexpected failures. SERVICE_STOPPED/SERVICE_RESTARTED describe interruptions. Full errors/source are not retained. See [privacy](privacy.md), [database operations](database.md) and the [6A walkthrough](stage-6a.md).

## Search and review context (6B)

Backend **0.9.0/API 1/schema 6** adds three operations (**39 total**) and optional context fields on review submission/results. Schema 6 adds identifier-frequency metadata and nullable job-context options without rebuilding review tables. Upgrade preserves old jobs/results/feedback/keys and defaults old jobs to diff-only. Refresh older indexes to populate identifier terms; existing filenames/symbols remain searchable with an explicit notice.

| Method | Address | Success | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/repositories/{repository_id}/search` | 200 | Ranked historical filename/symbol/identifier metadata. |
| GET | `/api/v1/repositories/{repository_id}/source` | 200 | Generation/hash-checked saved-source excerpt. |
| POST | `/api/v1/repositories/{repository_id}/context/preview` | 200 | Exact bounded context and selection report; no model/job. |

Index summaries now include `terms_count`; file detail also includes `terms: [{"term":"work","frequency":2}]`. Terms are bounded casefolded Python AST identifiers, not full-text source. At most 256 distinct terms/file, 64 characters/term and frequency capped at 100,000; omissions are disclosed. Literal strings/comments/docstrings/default values are excluded. The extractor version changes so the next refresh re-extracts older metadata.

### GET /api/v1/repositories/{repository_id}/search

**Address:** `http://127.0.0.1:8765/api/v1/repositories/{repository_id}/search`. Read authentication; no body. It searches retained metadata without opening source.

| Query | Contract |
| --- | --- |
| `q` | Required string, 1–200 characters; trimmed, nonblank. |
| `kind` | `all` (default), `filename`, `symbol`, `lexical`. |
| `limit` | Integer 1–50, default 20. |
| `offset` | Integer 0–100000, default 0. |

Filename/symbol matching uses a literal casefolded substring. Identifier matching takes at most eight unique Unicode identifier-like query terms, with any-term matching and higher scores for more matches. SQL parameters keep punctuation/query text literal. No wildcard syntax, regex, vectors or external search. Scoring: exact relative filename 110/substring 45; exact definition/qualified name 120/substring 65; lexical score 20 per matched term plus each frequency capped at 4. Order is score descending, then path/kind/detail. Scores are heuristics, not confidence. `all` can return several hit kinds for one file; totals count hits, not distinct files. Offset pages can shift across new generations.

```sh
curl --fail-with-body --get --header @"$api_auth_file" \
  --data-urlencode 'q=quantity' --data-urlencode 'kind=symbol' \
  --data-urlencode 'limit=20' "$api_base/repositories/$repo_id/search"
```

Response **200**, values illustrative:

```json
{
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "generation_id":"33333333-3333-4333-8333-333333333333",
  "query":"quantity",
  "kind":"symbol",
  "items":[{
    "path":"quantities.py",
    "content_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "kind":"symbol",
    "symbol":"quantity",
    "line_start":1,
    "line_end":5,
    "score":120,
    "reasons":["Definition name contains the literal query."]
  }],
  "total":1,"limit":20,"offset":0,
  "freshness":"not_checked",
  "limitations":["Ranked historical metadata; source freshness is checked only when opening an excerpt. Identifier search excludes comments and literal strings; scores are heuristics, not relevance probabilities."]
}
```

No completed index returns `generation_id:null`, empty items and total zero. `symbol` and line anchors are null for filename/lexical hits; lexical hits do not claim term positions. Skipped filename matches may have a null hash and cannot be opened as checked source. Invalid query/limits are 422; missing registration is 404; the usual 4 MiB response limit applies.

### GET /api/v1/repositories/{repository_id}/source

**Address:** `http://127.0.0.1:8765/api/v1/repositories/{repository_id}/source`. Read authentication; no body. This is a checked index-member lookup, with no arbitrary absolute file access.

| Query | Contract |
| --- | --- |
| `generation_id` | Required current completed index generation UUID. |
| `path` | Required exact indexed relative Python path, 1–4096 characters. |
| `content_hash` | Required 64-character lowercase hexadecimal SHA-256 from that generation. |
| `line_start` | Integer 1–1000000; default 1. |
| `line_end` | Integer 1–1000000; default 80; must be at least start. |

The backend checks current metadata/generation, registered root identity, current tracked/exclusion policy and saved-file hash through the bounded no-follow reader. Explicit opening permits an explicitly indexed non-ignored untracked path. The source is **saved_worktree**, even when the file also has staged content. Files are limited to 2 MiB UTF-8 text. The excerpt returns at most 200 lines and 32 KiB raw text; `line_end` is the actual last supplied line and `truncated` discloses an excerpt-bound omission. JSON escaping/line metadata can make the encoded response larger. Bounds beyond file EOF clamp to EOF; a start beyond EOF/reversed range is invalid.

```sh
curl --fail-with-body --get --header @"$api_auth_file" \
  --data-urlencode "generation_id=$generation_id" --data-urlencode 'path=quantities.py' \
  --data-urlencode "content_hash=$content_hash" --data-urlencode 'line_start=1' \
  --data-urlencode 'line_end=5' "$api_base/repositories/$repo_id/source"
```

Response **200**:

```json
{
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "generation_id":"33333333-3333-4333-8333-333333333333",
  "path":"quantities.py",
  "content_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "source_scope":"saved_worktree",
  "freshness":"matched_at_read",
  "line_start":1,"line_end":2,
  "lines":[{"line":1,"text":"def quantity(value):"},{"line":2,"text":"    return int(value)"}],
  "truncated":false
}
```

Errors: 404 `REPOSITORY_NOT_FOUND`/`INDEX_FILE_NOT_FOUND`; 409 `INDEX_CHANGED` for generation/metadata changes, `SOURCE_CHANGED` for changed/missing/oversized content and `SOURCE_UNAVAILABLE` for unsupported/disallowed source; 422 `SOURCE_RANGE_INVALID` or validation errors; 413 `SOURCE_EXCERPT_TOO_LARGE` if the first requested line cannot fit. Current untracked/exclusion selection failures can use 400 `INVALID_SELECTION`; root/Git errors retain their existing codes. Refresh metadata/search before retrying changed hashes. No source is reconstructed from history; matched-at-read is a past check and open documents do not update continuously.

### POST /api/v1/repositories/{repository_id}/context/preview

**Address:** `http://127.0.0.1:8765/api/v1/repositories/{repository_id}/context/preview`. Requires write authentication, including exact Origin and CSRF for cookie clients. It creates no job, persists no source and contacts no model. Body:

```json
{
  "scope":"unstaged",
  "paths":[],
  "snapshot_hash":null,
  "context":{"mode":"related","max_related_files":3},
  "max_bytes":8192
}
```

Scope/paths/hash follow review snapshot rules. `context` defaults to `{"mode":"diff_only","max_related_files":3}`. Mode is `diff_only`, `diff_ast`, or `related`; max-related-files is strict integer 1–5, default 3. `max_bytes` is strict integer 1024–16384, default 8192, for the **entire encoded model-input JSON**, including both changed and related source. Extra fields/invalid combinations return 422. Expanded modes reserve 60% for base diff context before adding enclosing AST/imports and optional related code; they can supply fewer changed lines than a diff-only preview with the same budget.

- `diff_only`: unchanged numbered changed-line baseline, no index needed.
- `diff_ast`: bounded enclosing definitions/imports from the **snapshot after-side**. Staged mode uses staged content, without requiring an index or model.
- `related`: AST mode plus ranked candidates from up to eight syntactic call/import/identifier names. All changed snapshot paths are excluded. At most ten source probes, 8 MiB total read charge, 2 MiB/file and 120 lines/related excerpt; at most the requested file count is supplied. Only currently tracked, included files matching indexed hashes qualify automatically. Candidate links are unresolved heuristics. A changed generation discards related excerpts. Missing index, parse failures, stale candidates and budget limits produce visible omissions/fallback.

After normal bounded snapshot collection, selection has a separate cooperative 15-second deadline. Context preparation failure uses `CONTEXT_TIMEOUT` (504). Cancellation/collection/Git/repository errors retain existing codes; stale snapshot is 409 `SNAPSHOT_CHANGED`. Snapshot collection and AST/filesystem operations are cooperative, not immediately preemptible. The response wrapper and selection metadata are outside the model-input byte budget; the existing 4 MiB response limit applies.

Response **200** ContextPreview: `repository_id`, `scope`, `snapshot_hash`, `selection` and `model_input`. The last object is the exact context payload the selector would supply: `scope`, `snapshot_hash`, `files` with numbered `before`/`after` and `added_lines`, and optional `related` entries with path/hash/scope/reasons/numbered `lines`. A new submission recollects inputs; preview does not pin source or authorize a future job.

`selection` fields:

| Field | Meaning |
| --- | --- |
| `requested`, `effective` | Requested mode and actual diff-only/AST/related mode after fallback. |
| `input_bytes` | UTF-8 bytes of encoded model-input JSON, within the chosen budget. |
| `related_files` | Actual related candidate count. |
| `generation_id` | Nullable consulted index generation, even if no candidate survives. |
| `items` | At most 40 references: path/hash/source_scope/role/line_start/line_end/reasons/truncated/nullable generation_id. Roles are enclosing_definition/imports/related_candidate. Source scopes are staged/unstaged/untracked/saved_worktree. |
| `skipped` | Path and omission reason. |
| `limitations` | Budget, parse, candidate/freshness/fallback disclosures. |

AST references describe enclosing ranges; truncated ranges may include unsupplied lines. Inspect the actual numbered model-input excerpts for exact coverage. The initial diff baseline is represented by `files`, not repeated as a selection item.

### Context fields on review submission and results

`POST /api/v1/reviews` accepts optional `context` with the same mode/max-related-files contract. Default diff-only preserves previous normalized request identities, including legacy deterministic and local-model keys. Expanded context is accepted only with `provider:"local_model"`; deterministic plus non-default mode returns 422. New non-default context participates in idempotency identity; retries preserve it while collecting fresh inputs.

```json
{
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "scope":"unstaged",
  "provider":"local_model",
  "local_model":{"runtime_url":"http://127.0.0.1:11434","model":"installed-model:tag","local_only":true,"max_context_bytes":8192},
  "context":{"mode":"related","max_related_files":3}
}
```

Local-model jobs use `local_model.max_context_bytes` for this same selector. Job summaries/details expose normalized `context`. Results add nullable `context_selection` and `context_stale_at_completion`. The latter is false when all selected related hashes/policies match at the completion check, true when a selected file changes/becomes disallowed, null when no related check occurs or freshness cannot be attested. `stale_at_completion` remains the independent selected-diff check. Neither is continuously live. Model `context_scope` is `changed_lines`, `diff_ast` or `related` according to effective mode. Context/no-checks metadata does not assert model comprehension.

Related excerpts are kept separate from changed-file evidence. The output validator continues to require every finding to use supplied changed after-side lines overlapping an added line; related-only paths are rejected. Source text/comments remain untrusted and a model can still generate incorrect advice. Results retain references/reasons/options/omissions and safe errors, not raw context/prompts/source. Validated finding text can quote source and is retained under existing history controls. See [privacy](privacy.md), [database operations](database.md) and the [6B walkthrough](stage-6b.md).

## Snapshot source labels and provenance contract (7A)

Backend **0.10.0/API 1/schema 7** adds four operations (**43 total**). Schema 7 creates separate label/event tables and indexes, preserving existing jobs/findings/feedback/keys/context/retention/index generations with a private pre-upgrade backup. The API never infers an author, agent or model. User labels are self-reports; missing/partial/conflicting evidence stays disclosed. There is no authorship percentage, real adapter or public event-ingestion endpoint in 7A.

| Method | Address | Success | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/repositories/{repository_id}/provenance` | 200 | Recollect saved input and resolve exact-snapshot source labels. |
| POST | `/api/v1/provenance/labels` | 201 | Explicitly label a collected file change/range as human or AI-assisted. |
| GET | `/api/v1/repositories/{repository_id}/provenance/labels` | 200 | Page historical label metadata without reading source. |
| DELETE | `/api/v1/provenance/labels/{label_id}` | 200 | Remove one label; source, Git and original reviews stay intact. |

### GET /api/v1/repositories/{repository_id}/provenance

**Address:** `http://127.0.0.1:8765/api/v1/repositories/{repository_id}/provenance`. Authenticated read; no body.

| Query | Contract |
| --- | --- |
| `scope` | `unstaged` default, `staged`, or `untracked`. |
| `path` | Repeat 1–20 relative paths only for untracked scope; required for that scope. Each string is 1–4096 characters. Normal shared-reader selection/exclusion rules apply. |
| `snapshot_hash` | Optional lowercase SHA-256 scope fingerprint. Recollection must match or return 409 SNAPSHOT_CHANGED. |

This uses the same registered/root-checked bounded saved-snapshot reader as reviews. It returns metadata only, never source/diffs. Labels match repository/scope/fingerprint/path/content hash. An unrelated change in the selected scope can invalidate the fingerprint too. Missing roots/changed identity/Git errors/BUSY use existing codes. Invalid scope/hash/queries return 422; invalid path selection returns 400. The encoded response cap is 4 MiB (413 RESPONSE_TOO_LARGE).

```sh
curl --fail-with-body --get --header @"$api_auth_file" \
  --data-urlencode 'scope=unstaged' --data-urlencode "snapshot_hash=$snapshot_hash" \
  "$api_base/repositories/$repo_id/provenance"
```

Response **200**, illustrative collected change:

```json
{
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "scope":"unstaged","paths":[],
  "snapshot_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "captured_at":"2026-12-01T00:00:00Z",
  "freshness":"matched_at_capture",
  "adapter_state":"unavailable",
  "files":[{
    "path":"quantities.py",
    "content_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "source_attribution":"unknown","status":"unknown","labelable":true,
    "ranges":[{"start":4,"end":5,"source_attribution":"unknown","status":"unknown","label_ids":[]}],
    "labels":[],"events":[],"limitations":[]
  }],
  "limitations":["Labels are explicit self-reports; no real adapter is enabled."]
}
```

`files` covers collected changes, including unsupported/skipped/deletion-only entries with visible limits and `labelable:false`. `content_hash` is null for skipped source. At most 200 resolved changed-after-side segments/file are supplied; exceeding this limit leaves the file unknown/unlabelable with a notice. Files with no added after-side lines cannot be labelled in 7A.

`source_attribution` is `unknown`, `user_labelled_human` or `user_labelled_ai`. A complete consistent kind across all added lines can produce that file-change label. `status` is `unknown`, `user_labelled`, `partial` (coverage gaps), `conflicting` (opposite kinds overlap), or `mixed_labels` (different kinds on separate ranges). Partial/conflicting/mixed file summaries remain unknown; individual nonconflicting segments can still show their explicit label. This is coverage of selected changed lines, not verified authorship. Each segment includes matching label IDs; `labels` includes full matching SourceLabel metadata. `events` contains only fixture evidence in this checkpoint and cannot change attribution to recorded_ai/mixed_recorded.

`matched_at_capture` is a historical read observation, not continuous freshness. Changed inputs are not remapped heuristically. Restoring an identical fingerprint can reveal its historical labels again; this does not establish edit lineage. For an old review, pass its stored scope/hash and **all** selected untracked paths. A stale refusal preserves original findings and historical labels; use the label-history operation below for metadata without reconstructing source.

### POST /api/v1/provenance/labels

**Address:** `http://127.0.0.1:8765/api/v1/provenance/labels`. Write authentication/Origin/CSRF required. Body:

```json
{
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "scope":"unstaged","paths":[],
  "snapshot_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "path":"quantities.py",
  "label":"user_labelled_ai",
  "range":{"start":4,"end":5}
}
```

| Field | Contract |
| --- | --- |
| `repository_id` | Required registered UUID. |
| `scope`, `paths` | Same saved-snapshot rules; default unstaged and `[]`, with 1–20 distinct paths for untracked only. Paths sorted for normalized identity. |
| `snapshot_hash` | Required exact lowercase SHA-256 scope fingerprint captured by changes/provenance/review. |
| `path` | Required canonical relative `.py` path, 1–4096 characters; no absolute/traversal/Git-metadata/NUL path. Must be a collected allowed change with added after-side lines. |
| `label` | Required `user_labelled_human` or `user_labelled_ai`. Recorded attribution cannot be submitted as a user label. |
| `range` | Optional/null for all added after-side lines of this file change. Otherwise `{start,end}` strict integers 1–1000000, end ≥ start, at most 1000 contiguous lines, **every line changed on the collected after-side**. |

Extra fields, booleans in ranges and malformed kinds/hashes/IDs return 422. Free-text notes, raw source, model or agent identifiers are not accepted as label fields. Range/target selection failures return 400 LABEL_RANGE_INVALID/LABEL_TARGET_INVALID. Stale fingerprint is 409 SNAPSHOT_CHANGED. Missing registration is 404. Root/collection limits retain existing behavior.

Response **201** SourceLabel:

```json
{
  "id":"22222222-2222-4222-8222-222222222222",
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "scope":"unstaged","paths":[],
  "snapshot_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "path":"quantities.py","label":"user_labelled_ai","range":{"start":4,"end":5},
  "content_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "created_at":"2026-12-01T00:00:00Z","source":"user_action"
}
```

The server validates the snapshot before storing metadata. Repeating the same normalized target/range/kind returns the original ID/timestamp with 201; no extra row is created. This does not use Idempotency-Key. A replay after saved input changes is refused as stale; inspect history after an ambiguous response. Different ranges/kinds remain separate records; contradictory labels do not silently overwrite. The bound is **500 labels/repository**; new distinct targets beyond it return 409 PROVENANCE_LIMIT. Deduplicated targets remain readable. Remove older labels explicitly to make space.

### GET /api/v1/repositories/{repository_id}/provenance/labels

**Address:** `http://127.0.0.1:8765/api/v1/repositories/{repository_id}/provenance/labels`. Authenticated read; no body. `limit`: integer 1–100, default 50; `offset`: integer 0–100000, default 0; optional `snapshot_hash`: exact lowercase SHA-256 filter. Missing repository is 404; invalid filters are 422; encoded responses over 4 MiB return 413 with smaller-page guidance.

Returns **200** LabelPage with `repository_id`, SourceLabel `items`, `total`, `limit`, `offset`. Ordering is newest insertion first, not a continuous event-history claim. Total/page share one transaction; changes between requests can shift offset pages. No source read is made, so historical labels remain inspectable when files are stale/missing. Values include selected paths, hashes, ranges, kinds and timestamps, never source or a free-text note.

```sh
curl --fail-with-body --header @"$api_auth_file" \
  "$api_base/repositories/$repo_id/provenance/labels?limit=20&offset=0"
```

### DELETE /api/v1/provenance/labels/{label_id}

**Address:** `http://127.0.0.1:8765/api/v1/provenance/labels/{label_id}`. Write authentication/Origin/CSRF required; no body. Returns **200** `{"id":"<label UUID>","deleted":true}`. Missing/deleted ID is 404 LABEL_NOT_FOUND; malformed UUID is 422. Deleting a conflicting label can reveal remaining labels or return coverage to unknown. There is no automatic POST/DELETE retry.

```sh
curl --fail-with-body --request DELETE --header @"$api_auth_file" \
  "$api_base/provenance/labels/$label_id"
```

Only that active metadata row is removed. Source/Git, original jobs/findings and independent backups/open documents remain. Review history retention/deletion and index clearing do not delete provenance. Registration removal cascades labels and fixture events. No bulk/automatic provenance retention is introduced.

### Neutral event contract and reserved attribution

The authenticated OpenAPI includes RecordedEvent/ProvenanceEvidence models through report metadata. **There is no public event-ingestion operation, real adapter or agent configuration change in 7A.** The internal FixtureAdapter validates synthetic events and round-trips metadata for tests; it reports `supported:false`. An example event contract, not an HTTP submission:

```json
{
  "event_id":"33333333-3333-4333-8333-333333333333",
  "workspace_id":"11111111-1111-4111-8111-111111111111",
  "adapter":"fixture","adapter_version":"1",
  "observed_at":"2026-12-01T00:00:00Z",
  "relative_path":"sample.py","event_kind":"replace",
  "agent_name":"synthetic-agent","model_name":null,"session_id_hash":null,
  "before_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "after_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "range_old":{"start":1,"end":1},"range_new":{"start":1,"end":1}
}
```

Event IDs/workspace IDs are UUIDs. Adapter/version and optional independent agent/model names are 1–128 characters without ASCII controls. Time must include a timezone. Relative paths follow the canonical Python-path rules. Kinds are insert/delete/replace/rename; pre/post hashes and hashed session ID are optional lowercase SHA-256 strings; old/new ranges are independently optional validated LineRanges. Unknown fields/raw source/transcripts/session IDs are rejected. An absent model stays null even when an agent is named.

Fixture normalization adds `origin:"fixture"`, target scope/snapshot, `mapping_status` (`exact_file`, `exact_hunk`, `unmapped`, `ambiguous`) and fixed explanatory `notes`. Mapping requires exact pre/post hashes, bounded 64 KiB/1000 lines per side and an exact operation/range match for a hunk. Missing hashes, staged scope, renames and later edited/moved/undone content stay unmapped; unchanged transitions/range mismatches are ambiguous. A matching file-only event is not line authorship. Fixture events never establish recorded_ai/mixed_recorded, including overlaps. No snapshot/lineage survives arbitrary edits. Internal fixture storage is capped at 500 events/repository and rejects nonfixture insertion; IDs cannot be rebound to different evidence.

The existing Finding.source_attribution stays `unknown` in immutable review results. Both clients inspect source labels separately using the stored review fingerprint. Review provider/model identity is independent of source labels and event identities. See the [7A guide](stage-7a.md), [privacy](privacy.md) and [decision](decisions/0010-snapshot-source-labels.md).

## Codex capability and example inspection (7B.1)

Backend **0.11.0/API 1/schema 7** adds two operations (**45 total**), without a database migration. Capture remains unsupported/disabled. The endpoints neither launch/detect Codex nor enable hooks, read transcripts or insert provenance. This is a dated assessment and explicit-example inspector; real capture requires the later 7B.2 opt-in/validation checkpoint.

| Method | Address | Success | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/provenance/adapters` | 200 | Dated adapter assessment, not installed runtime discovery. |
| POST | `/api/v1/repositories/{repository_id}/provenance/codex/inspect` | 200 | Inspect supplied hook metadata/header hints without capture or persistence. |

### GET /api/v1/provenance/adapters

**Address:** `http://127.0.0.1:8765/api/v1/provenance/adapters`. Authenticated read; no body/query or repository registration required. Returns **200** AdapterCapabilities. Representative shape (limitations abbreviated):

```json
{
  "items":[{
    "id":"codex_hooks","agent_name":"Codex","state":"capture_not_validated",
    "supported":false,"enabled":false,"reviewed_at":"2026-12-01",
    "reviewed_cli_version":"0.171.0-alpha.13.2","runtime_detection":"not_performed",
    "sources":["https://learn.chatgpt.com/docs/hooks","https://learn.chatgpt.com/docs/app-server"],
    "tool_paths":[{"path":"apply_patch","status":"documented_hooks","limitation":"No real pre/post capture has been validated."}],
    "limitations":["Dated assessment only; no live detection, hook setup or authorship claim."]
  }]
}
```

The full response describes apply_patch, shell/unified-exec, MCP/editor and manual/paste paths. Path status is `documented_hooks`, `not_validated` or `not_observed`, with a reason. Reviewed CLI/version/date describe the investigation, not the running user's installed software or universal compatibility. Support/enabled remain literal false; the candidate state is not a promise of successful capture. Existing authentication errors apply. See the [source/evidence report](codex-capability-investigation.md).

```sh
curl --fail-with-body --header @"$api_auth_file" "$api_base/provenance/adapters"
```

### POST /api/v1/repositories/{repository_id}/provenance/codex/inspect

**Address:** `http://127.0.0.1:8765/api/v1/repositories/{repository_id}/provenance/codex/inspect`. Write authentication/Origin/CSRF required. The body contains a deliberately supplied example, not a captured/attested event:

```json
{
  "event":{
    "hook_event_name":"PostToolUse",
    "session_id":"synthetic-session","turn_id":"synthetic-turn","tool_use_id":"synthetic-tool",
    "cwd":"/absolute/canonical/registered/root",
    "tool_name":"apply_patch","model":null,
    "tool_input":{"command":"*** Begin Patch\n*** Update File: sample.py\n@@\n-old\n+new\n*** End Patch"},
    "tool_response":{"example":true}
  }
}
```

Replace cwd with the registration's canonical root, including `/private/tmp` resolution on macOS. The service checks registered root identity and **exact cwd equality**; aliases/subdirectories are not silently rebound. No candidate source file is opened and no snapshot or model is collected.

| Field | Contract |
| --- | --- |
| `event` | Required JSON object; top-level wrapper rejects other fields. |
| `hook_event_name` | Required `PreToolUse` or `PostToolUse`. |
| `session_id`, `turn_id`, `tool_use_id`, `tool_name` | Required UTF-8 strings, 1–128 characters, without ASCII control characters. |
| `cwd` | Required UTF-8 string 1–4096 characters equal to the registered canonical root. |
| `model` | Optional/null supplied UTF-8 metadata string, same 1–128/no-ASCII-control bound. Never inferred. |
| `tool_input` | Optional JSON object, default `{}`. Only canonical apply_patch's string `command` is inspected. |
| `tool_response` | Optional JSON value. Presence is reported; contents/success are not interpreted or returned. |
| Other event fields | Ignored, including transcript paths, permission fields and caller-claimed hashes; not persisted or echoed. This is a narrow inspection subset, not full upstream schema validation. |

Only exact tool_name `apply_patch` uses header scanning. A command must have the explicit Begin/End Patch envelope and fit 16 KiB UTF-8; otherwise it yields `no_candidate_paths` with an omission. Recognized Add/Update/Delete File and Move-to headers produce at most **20 distinct path/action hints**, with canonical relative `.py` path validation. Unsafe/unsupported hints are omitted. These are not parsed/applied diffs, actual operations, exclusion-policy checks, symlink checks or verified ranges. Shell/MCP/direct-write/alias tool payloads yield `unsupported_tool` without command execution or filename inference.

Response **200** CodexHookInspection:

```json
{
  "repository_id":"11111111-1111-4111-8111-111111111111",
  "adapter_id":"codex_hooks","input_origin":"supplied_example",
  "capture_verified":false,"source_attribution":"unknown","status":"recognized_format",
  "hook_event_name":"PostToolUse","tool_name":"apply_patch","supplied_model_name":null,
  "session_id_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "invocation_id_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "candidates":[{"path":"sample.py","operation_hint":"update"}],
  "has_tool_response":true,"omissions":[],
  "limitations":["Format recognition does not verify event origin, successful edits or authorship."]
}
```

`status` is `recognized_format`, `unsupported_tool`, `no_candidate_paths` or `partial` (some hints omitted/truncated). Hint kinds are add/update/delete/move, not normalized edit evidence. A failed/null tool response does not become success: has_tool_response indicates only explicit field presence. A missing supplied model is null. Session identifiers use namespaced SHA-256; invocation identifiers hash session/turn/tool ID together, so supplied pre/post examples can correlate without echoing raw IDs. These hashes do not encrypt/attest identity or establish a continuous edit history.

No raw command/output, transcript path or raw session/turn/tool-call ID is returned or persisted. No event, label, job or capture setting is created, and immutable review findings remain unchanged. Body limit is the usual **64 KiB**; oversized requests return 413 REQUEST_TOO_LARGE. Invalid known metadata/wrapper fields return 422, missing registration 404, wrong cwd 409 HOOK_WORKSPACE_MISMATCH, and root identity/unavailability retain existing 409 errors. Oversized/malformed command content within an otherwise valid event is an omission, not an executed operation.

```sh
curl --fail-with-body --request POST --header @"$api_auth_file" \
  --header 'Content-Type: application/json' --data-binary @/tmp/codetrace-hook-example-request.json \
  "$api_base/repositories/$repo_id/provenance/codex/inspect"
```

The example request file must contain the `{event: ...}` wrapper. CLI `provenance codex-inspect` accepts only the inner event object from an explicitly selected file or stdin and adds the wrapper. CLI/UI impose an additional **16 KiB whole-example bound**; CLI errors are HOOK_EXAMPLE_TOO_LARGE/INVALID_HOOK_EXAMPLE, with exit 1 and no raw echo. CLI examples are not discovered from agent logs/configuration. The inspector's ordinary JSON response is not a Codex hook decision/collector response; it must not be installed as an active hook command. See [7B.1 testing](stage-7b-1.md), [privacy](privacy.md) and the [decision](decisions/0011-codex-capability-inspection.md).

## Standalone Codex validation lab (7B.2 preparation)

Backend package **0.12.0** introduced `codetrace-codex-lab`. This is an offline experimental CLI, with **no HTTP address, service token, database migration or new API operation**. The current API has **58 operations/46 paths** including persistent evaluations; its adapter assessment still reports capture unsupported/disabled. The lab does not ingest events into the backend or enable production attribution.

| Command | Input | Output / failure behavior |
| --- | --- | --- |
| `codetrace-codex-lab prepare DIRECTORY` | New private directory under an OS temporary root, outside existing Git workspaces. | JSON with canonical workspace/proposal/destination paths and active_configuration_written false. Creates one synthetic sample.py and private lab metadata/SQLite. Does not install hooks. Existing targets are refused. |
| `codetrace-codex-lab collect --lab DIRECTORY` | One UTF-8 JSON object on stdin, at most 64 KiB; same narrow pre/post metadata subset as the inspector. Exact lab-workspace cwd, canonical apply_patch/Bash or mcp__ tool name required. | No stdout/stderr, exit 0 for handled collection errors so it supplies no blocking/permission decision. Valid observations retain metadata plus the watched sample.py fingerprint. Fixed diagnostics record eligible validation failures. Unavailable/corrupt/locked lab state may prevent diagnostics. |
| `codetrace-codex-lab report --lab DIRECTORY` | Existing intact private lab. | Explicit JSON with bounded observations/pairs, diagnostic counts and the current watched-file fingerprint. Attribution unknown, capture_verified/capture_supported false. Invalid state fails with fixed CODEX_LAB_INVALID, exit 1, without raw input/errors. |

At most **100 observations** are retained. Each snapshot reads at most **64 KiB + 1 byte** from the fixed regular, single-link UTF-8 `sample.py`; symlinks, hardlinks, nonregular files, changed reads, unsupported encoding and oversized files have no content hash. Root identity is bound when preparing the lab. File content is transient; there are no stored diffs/ranges. Raw command/output/transcript fields and unhashed IDs are discarded. Hashes are correlation/content identifiers, not encryption or process attestation.

Pair statuses are `incomplete`, `ambiguous`, `file_unavailable`, `fingerprint_changed` and `fingerprint_unchanged`. A pair is ambiguous for reordered phases, duplicate phases, changed tool/model metadata or overlapping invocations. Fingerprint changes are observations between callbacks; neither tool success nor exclusive responsibility is inferred. Missing response/model metadata is not reconstructed. Current-file equality cannot prove continuous edit history or rule out an edit followed by undo. See the [lab guide](stage-7b-2.md) for explicit proposal review, activation approval, normal hook trust and owned-file cleanup.

## Saved-run comparison (7C.1)

Backend **0.13.0/API 1/schema 7** adds one authenticated read operation, bringing the API to **46 operations/37 paths**. No comparison job, database migration or model/agent invocation is created. Dashboard/extension 0.9.0 consume this operation in 7C.2; the service version, routes and schema are unchanged.

### GET /api/v1/reviews/compare

**Address:** `http://127.0.0.1:8765/api/v1/reviews/compare`.

**Authentication:** bearer token or same-origin browser session. Cookie requests require the existing Origin rules; GET needs no CSRF header. **Body:** none. **Query:**

| Parameter | Required | Constraint |
| --- | --- | --- |
| `baseline_id` | Yes | Saved completed review UUID. Baseline is the caller-selected reference, not necessarily the older timestamp. |
| `candidate_id` | Yes | A distinct saved completed review UUID from the same repository registration. |

```sh
curl --fail-with-body --get --header @"$api_auth_file" \
  --data-urlencode "baseline_id=$baseline_id" \
  --data-urlencode "candidate_id=$candidate_id" \
  "$api_base/reviews/compare"
```

CLI equivalent:

```sh
backend/.venv/bin/codetrace-server jobs compare "$baseline_id" "$candidate_id" --data-dir /tmp/codetrace-demo-state
```

**Response 200:** `ReviewComparison`, with these fields:

| Field | Meaning |
| --- | --- |
| `computed_at` | UTC timestamp of this transient calculation; no persisted comparison ID. |
| `candidate_only` | Always true: these are finding candidates, not verified introductions/fixes. |
| `matching_version` / `matching_fields` | `exact_location_title_v1` and its ordered tuple fields. |
| `baseline` / `candidate` | Full original ReviewJob objects, including result/findings. See GET /jobs/{job_id}; includes scopes, paths, hashes/base reference, limits/exclusions, requested provider/context, actual model/digest/runtime, context selection, coverage/skips, limitations and historical freshness. |
| `input_differences` | Changed saved fields among scope, paths, snapshot_hash, base_ref, limits and exclusions. Empty does not establish an atomic or continuous source history. |
| `configuration_differences` | Changed request.provider/local_model/context or result.provider/model/model_digest/runtime_version/rule_ids/context_scope/context_selection. Context metadata can differ despite the same requested mode. |
| `counts` | Original baseline_findings/candidate_findings totals, plus numbers of added/resolved/persisting/ambiguous **groups**. Duplicate groups may contain multiple findings. |
| `groups` | Ordered exact-key groups: match_key SHA-256, status, baseline_finding_ids and candidate_finding_ids. IDs refer to the corresponding original result. At most 200 groups/100 findings per run. |
| `warnings` | Fixed matching/interpretation limits plus input, configuration, omitted-check and stale/unknown-completion disclosures where relevant. Original result limitations/skips remain in each run. |

Selected fields from an illustrative response (computed_at, matching_fields, warnings and the full original baseline/candidate jobs omitted here):

```json
{
  "candidate_only": true,
  "matching_version": "exact_location_title_v1",
  "input_differences": ["snapshot_hash"],
  "configuration_differences": [],
  "counts": {
    "baseline_findings": 1,
    "candidate_findings": 0,
    "added": 0,
    "resolved": 1,
    "persisting": 0,
    "ambiguous": 0
  },
  "groups": [{
    "match_key": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "status": "resolved",
    "baseline_finding_ids": ["11111111-1111-4111-8111-111111111111"],
    "candidate_finding_ids": []
  }]
}
```

Matching uses exact rule_id, rule_version, path, side, line_start, line_end, category, severity and title after Unicode casefolding and whitespace splitting/joining. There is no Unicode compatibility normalization or fuzzy/line-shift/rename matching. IDs, stored snapshot-bound finding fingerprints, explanation/evidence/actions, model identity, feedback and source labels are excluded. Matching coordinates/titles across different source snapshots can coincide without describing the same issue. A changed title/range/category/severity can become one added plus one resolved candidate. Duplicate keys on either side are ambiguous even when the other side is empty; no arbitrary pairing or deduplication occurs. Group order follows the tuple; finding-ID lists are sorted.

The service reads both runs and findings in one SQLite read transaction. It never reads current files, Git, labels or a model; a missing current repository root does not prevent historical comparison. Different scopes/policies/providers/context are allowed and disclosed, not silently treated as controlled experiments. Original completion freshness is historical; opening current evidence still requires the usual scope/hash checks. The response can contain source quoted in retained model prose. Fewer findings or a resolved group is not proof of quality improvement, correctness, a fix or authorship.

**Bounds/errors:**

| Status | Code / reason |
| --- | --- |
| 401 / 403 | Existing authentication/session/Origin protections. |
| 422 | Missing/malformed UUID query values. |
| 404 | JOB_NOT_FOUND: either review was deleted, pruned or never existed. |
| 409 | COMPARISON_SAME_RUN: identical IDs. |
| 409 | COMPARISON_NOT_COMPLETED: either run is queued/running/failed/cancelled/interrupted or has no retained result. |
| 409 | COMPARISON_REPOSITORY_MISMATCH: different repository registration IDs. |
| 409 | COMPARISON_LIMIT: over 100 retained findings in a run; no truncation/partial counts. |
| 409 | COMPARISON_UNAVAILABLE: incompatible/corrupt retained result or a finding bound to a different snapshot. |
| 413 | RESPONSE_TOO_LARGE: serialized response exceeds 4 MiB; no partial comparison. |

Common service/database errors follow existing safe envelopes. Comparisons do not change jobs, labels, feedback, retention or keys and are not persisted. A returned comparison is a historical copy; later reads fail after deletion. The CLI uses the same API and a 4 MiB response bound, exits 0 on success and 1 with a safe code on failure. See the [7C.1 walkthrough](stage-7c-1.md) and [decision](decisions/0013-historical-candidate-comparison.md).


### Dashboard and VS Code comparison consumers (7C.2)

The dashboard's **Compare saved reviews** and native **Compare Saved Reviews** use this read operation with explicit baseline/candidate UUIDs. Both validate repository/run identities, completed results, group references/cardinalities and full counts before rendering. They render metadata/prose as text; no model text becomes HTML or an executable link. Matching remains exclusively in the backend.

Severity, category, rule, literal case-insensitive path text (maximum 256 characters), and comparison-group status are **local view filters**. There are no new HTTP filter parameters or write requests. A matching finding keeps its entire comparison group visible, including ambiguous members; full group counts and original finding totals do not change. Single-review finding filters also leave original results/feedback intact. History-list filters retain their existing server-side meaning.

Pins/reports are memory-only and survive history paging/filtering. Cancelling a comparison closes/ignores its read without cancelling reviews. Connection/repository changes and obsolete responses cannot replace the current selection. Explicit history refresh or local history mutations invalidate the report; compare again to observe external deletion/retention. Pins remain except that native confirmed history deletion resets the selected review and comparison IDs. Deleted-run errors clear the current report.

A comparison is not current evidence. Opening either side first GETs `/api/v1/jobs/{job_id}`, verifies retained finding membership and original scope/snapshot/all untracked paths, then uses the existing repository diff operation with those original preconditions. Stale source is refused while historical results remain visible; missing history invalidates the report. This is a checked read at that time, not a continuous filesystem guarantee. Already opened editor documents remain independent historical copies. See the [client walkthrough](stage-7c-2.md).


## Offline evaluation CLI (8A.1; no HTTP operation)

Backend **0.14.0/API 1/schema 7** keeps **46 operations/37 paths**. The `evaluations` CLI calls shared Python services directly and intentionally does not use an API address, HTTP request body, bearer token, cookie/CSRF or service data directory. It works while the service is stopped. 8A.1 added no HTTP operation; 8A.2 below adds persistent service jobs while preserving these offline commands.

| Command | Inputs / output |
| --- | --- |
| `evaluations datasets` | Bundled IDs/versions/content SHA-256, split/label counts and draft-label limitations. |
| `evaluations dataset python-review-v1` | Metadata plus case IDs, split assignments, labels/rationales and exact expected issue anchors; omits before/after source. |
| `evaluations run python-review-v1` | Deterministic offline run; `--split development` default, or `held_out`/`all`; `--timeout` integer 1–300 seconds, default 60; optional `--output PATH` creates a new private JSON report. |

The run response/report contains `format_version`, run UUID, execution status/timestamps/duration, dataset version/hash/label provenance, selected split/configuration, backend/engine/Python/Git/system/architecture versions, `matching_policy`, limitations, aggregate metrics and per-case status/checks/skips/findings/matches/misses. No fixture source, full diff, prompt, absolute temporary root or service credential is retained in the report. JSON is bounded to 4 MiB. Existing output destinations and final symlinks are refused; parent directories must already exist. There is no custom dataset-path/import or local-model option yet.

Exit 0 means the selected cases executed successfully, not that every issue was found. Exit 2 preserves an incomplete/failed/cancelled report, with unfinished known issues still counted as misses. Exit 1 covers setup/input/output errors. Safe codes include EVALUATION_DATASET_NOT_FOUND, EVALUATION_DATASET_INVALID, EVALUATION_OPTIONS_INVALID, EVALUATION_SPLIT_EMPTY, EVALUATION_GIT_FAILED, EVALUATION_CASE_FAILED, EVALUATION_TIMEOUT, EVALUATION_CANCELLED, EVALUATION_OUTPUT_EXISTS and EVALUATION_REPORT_TOO_LARGE; private-file failures use existing file codes. A deadline is cooperative, with existing bounded Git/AST work checked at boundaries.

Precision/recall are draft-label exact rule/anchor proxies, not human-validated model usefulness. Undefined denominators are null. Provenance is `not_evaluated` with null rates. See the [evaluation protocol](evaluation.md) for complete definitions and the [8A.1 walkthrough](stage-8a-1.md) for examples.

## Persistent evaluation jobs (8A.2)

Backend **0.15.0/API 1/schema 8** adds **8 operations**, bringing the API to **54 operations/43 paths**. Evaluations use named bundled synthetic datasets and the existing deterministic runner/scorer. Deterministic execution requires no repository registration or model. Custom dataset paths and source uploads are not accepted. Explicit model options are supported from 8A.3 below. Schema 8 stores original source-free manifests and job/report metadata; schema-7 upgrade creates a private backup.

All operations require bearer authentication or the existing browser-session read/write guards. Cookie writes need exact Origin plus CSRF; reads need the existing Origin/session proof. Common safe error envelopes, request IDs, no-store and body bounds apply. There is no automatic mutation retry. Idempotency keys are scoped to evaluation submission/retry, stored hashed, and never included in results.

### GET /api/v1/evaluation-datasets

**Address:** `http://127.0.0.1:8765/api/v1/evaluation-datasets`. **Body:** none. Query `limit` defaults 20, range 1–100; `offset` defaults 0, range 0–100000.

Returns **200** `{items, total, limit, offset}` for currently installed bundles. Each summary includes format/id/version/title, license/labelling provenance and limitations, SHA-256, whole-corpus case/split/label counts and known-issue count. Pagination is over sorted dataset IDs. This read does not insert dataset rows. It describes installed bundles; saved jobs retain their original manifests separately.

### GET /api/v1/evaluation-datasets/{dataset_id}

**Address:** `http://127.0.0.1:8765/api/v1/evaluation-datasets/python-review-v1`. **Body/query:** none. Dataset IDs match `[a-z][a-z0-9_-]{0,63}`; unknown valid IDs return **404 EVALUATION_DATASET_NOT_FOUND**.

Returns **200** the summary plus `cases`: ID/split/title/label/rationale/tags, expected issue IDs/kinds/rule identities/path/ranges/explanations, limits and paths. Before/after source is omitted. The corpus is public synthetic package data; its labels remain draft and not independently reviewed.

### POST /api/v1/evaluations

**Address:** `http://127.0.0.1:8765/api/v1/evaluations`. Optional `Idempotency-Key`: existing 8–128 character ASCII letters/digits/underscore/hyphen contract. Duplicate key headers are rejected. **JSON body:**

```json
{
  "dataset_id": "python-review-v1",
  "split": "development",
  "provider": "deterministic",
  "timeout_seconds": 60,
  "expected_sha256": null
}
```

| Field | Contract |
| --- | --- |
| `dataset_id` | Required bundled ID, with the identifier pattern above. No filesystem path/import. |
| `split` | `development` default, `held_out` or `all`; an empty split is rejected. |
| `provider` | `deterministic` default, or `local_model` with explicit options; see the 8A.3 model contract below. Unknown fields return 422. |
| `local_model`, `context`, `case_ids` | Optional model/context configuration and selected bundled case IDs; defaults null/diff-only/entire split. See 8A.3 below. |
| `timeout_seconds` | Strict integer 1–300, default 60. Cooperative execution deadline; it excludes queue waiting. Existing bounded Git/AST work can finish before observing cancellation/deadline. |
| `expected_sha256` | Optional null or lowercase 64-character SHA-256 from catalog/detail. A mismatch returns 409 before enqueue. |

Returns **202 EvaluationJob**. Submission pins original dataset hash/version/manifest, evaluator version/policy and normalized options in the same transaction as the queued job. Identical key/body/retry-parent replays return the same ID, including a terminal result; differing request identity returns **409 IDEMPOTENCY_CONFLICT**. Replay does not rerun work. Queued/running evaluations share the service's FIFO and capacity with reviews/indexes.

Every detail response has:

| Fields | Meaning |
| --- | --- |
| `id`, `kind` | Stable UUID; kind is `evaluation`. The saved report uses the same UUID. |
| `status`, `stage` | queued/running/completed/failed/cancelled/interrupted; stage is `evaluating` while active, otherwise null. |
| `dataset_sha256`, `dataset` | Original pinned hash and complete source-free historical manifest. |
| `options`, `backend_version`, `matching_policy` | Original dataset/split/provider/deadline/hash precondition and queued evaluator identity. |
| `processed_cases`, `total_cases` | Attempted cases and selected-case total. Not-run cases do not increase progress. |
| `cancel_requested`, `retry_of` | Durable cancellation state and optional parent UUID. |
| `created_at`, `started_at`, `finished_at` | Timezone-aware lifecycle timestamps; start/finish may be null. |
| `error_code`, `error_message` | Safe terminal diagnostics, otherwise null. |
| `result` | Null until a report is retained, or the typed evaluation report described below. |
| `judgments`, `judgment_summary` | Revision-checked human decisions (including clear tombstones) and model quality summary; detail only. See 8A.3 below. |

The report contains format/id/execution status/timestamps/duration, original dataset summary, split/configuration/environment, matching policy/metric basis/limitations, aggregate metrics, explicit unevaluated provenance and per-case statuses/checks/skips/findings/scores/matches/misses. See [metric definitions](evaluation.md). Dataset metadata describes the whole corpus; metrics and outcomes describe the selected split. Labels refer to public synthetic source; model finding text can quote source. Raw source/diff/prompt/private root/token are not stored. All report fields are defined in authenticated OpenAPI and the generated shared contract.

### GET /api/v1/evaluations

**Address:** `http://127.0.0.1:8765/api/v1/evaluations`. **Body:** none.

| Query | Contract |
| --- | --- |
| `limit`, `offset` | Default 20/0; limit 1–50, offset 0–100000. |
| `dataset_id` | Optional valid identifier; filters retained dataset ID. |
| `status` | Optional queued/running/completed/failed/cancelled/interrupted. |
| `split` | Optional submitted selection: development/held_out/all. |

Returns **200** `{items, total, limit, offset}`, newest creation/UUID first. Summaries omit `result`, `judgments` and `judgment_summary`; `dataset` omits the per-case manifest. The SQL projection omits result JSON. Filters narrow this listing only, not deletion or report denominators. Unknown valid filter values return empty pages when no record matches; malformed/enumeration values return 422.

### GET /api/v1/evaluations/{evaluation_id}

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/<UUID>`. **Body/query:** none. Returns **200 EvaluationJob**, or **404 EVALUATION_NOT_FOUND** after deletion or for an unknown UUID; malformed UUID is 422.

Inspection reads retained metadata and does not run the evaluator or re-read fixture source. Completed reports remain available after restart. Before execution, queued jobs check the installed dataset/evaluator against the original pin; an unavailable/changed asset or evaluator fails visibly. Formerly running jobs become interrupted on restart, or cancelled if cancellation was already requested. There is no per-case resume. Corrupt/incompatible retained data returns **409 EVALUATION_UNAVAILABLE**, without echoing its payload.

A successful execution is completed even with false positives/misses. Case failures or timeout produce a failed job with a completed-with-errors/timed-out report. A cooperative cancellation can retain a cancelled partial report. Selected known issues remain in report denominators even when not run. Fatal/invalid/oversized reports have no retained result. Stored responses include metadata within the 4 MiB bound; no report is silently truncated. Existing history retention does not prune evaluations.

### POST /api/v1/evaluations/{evaluation_id}/cancel

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/<UUID>/cancel`. **Body:** none. Returns **200 EvaluationJob**. Queued work becomes cancelled immediately, with no result. Running work records cancellation and signals its active worker. Cancellation is cooperative; inspect until terminal. Already terminal jobs are returned unchanged.

A cancellation accepted before final commit wins over completion. If a completed report had already been calculated, it is discarded rather than attached as successful to a cancelled job. Graceful service shutdown marks active work interrupted and preserves queued jobs. Abrupt termination is recovered on the next startup.

### POST /api/v1/evaluations/{evaluation_id}/retry

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/<UUID>/retry`. **Body:** none. Optional Idempotency-Key follows the same contract as submission. Returns **202 EvaluationJob** with a new ID and `retry_of`.

Only failed/cancelled/interrupted jobs can be retried; other states return **409 JOB_NOT_RETRYABLE**. Retry keeps the original dataset hash/split/provider/deadline, captures the installed evaluator version and starts the selected split again. Changed/unavailable original datasets fail the hash precondition; use a new explicit submission to choose changed data. It does not mutate the parent report. Deleting a parent later sets surviving retry_of links to null.

### DELETE /api/v1/evaluations/{evaluation_id}

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/<UUID>`. **Body:** none. Returns **200**:

```json
{"deleted_evaluations": 1, "deleted_datasets": 1}
```

`deleted_datasets` is 0 when another job still references the manifest, otherwise 1. Queued/running work returns **409 EVALUATION_ACTIVE**; cancel and wait first. Deletion removes the active report/key and collects an unreferenced manifest, while bundled source remains installed. A later submission can reuse the deleted key. It does not delete repositories, review/index history, source labels, independent exports or backups. Repeated deletion of a missing UUID returns 404. The CLI requires `--yes` for this operation.

### Evaluation lifecycle errors and CLI

| Status / code | Meaning |
| --- | --- |
| 400 / 401 / 403 / 422 | Existing header/authentication/Origin/CSRF/body/parameter validation guards. |
| 404 EVALUATION_DATASET_NOT_FOUND / EVALUATION_NOT_FOUND | Unknown installed dataset or missing retained evaluation. |
| 409 EVALUATION_DATASET_CHANGED | Hash precondition mismatch, or queued inputs unavailable/changed; worker failures are stored on the job. |
| 400 EVALUATION_SPLIT_EMPTY / 409 EVALUATION_DATASET_INVALID | Empty selection or invalid bundled dataset. |
| 409 EVALUATION_ACTIVE / JOB_NOT_RETRYABLE | Lifecycle guard for delete/retry. |
| 409 IDEMPOTENCY_CONFLICT | Key belongs to different normalized request/retry parent. |
| 409 EVALUATION_DATASET_LIMIT / QUEUE_FULL / JOB_LIMIT | 100 dataset manifests, 100 pending jobs or 1,000 total jobs reached; job caps cover all three job families. |
| 409 EVALUATION_UNAVAILABLE | Retained data cannot be decoded/validated. Preserve it before recovery. |
| 413 RESPONSE_TOO_LARGE | Encoded read exceeds 4 MiB; reduce page size. |
| 503 SERVICE_STOPPING / DATABASE_ERROR | Existing safe service/storage failure handling. |

Worker-only codes include EVALUATION_CONFIGURATION_CHANGED, EVALUATION_TIMEOUT, EVALUATION_CASE_FAILED, EVALUATION_RESULT_INVALID, EVALUATION_REPORT_TOO_LARGE and EVALUATION_FAILED, plus existing service-stop/restart diagnostics. Failed/time-limited runs must be inspected through their job/result; a POST that successfully enqueued work still returns 202.

```sh
backend/.venv/bin/codetrace-server evaluations catalog --dataset-id python-review-v1 --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations start python-review-v1 --split all --idempotency-key evaluation-demo-001 --data-dir /tmp/codetrace-stage8a2
evaluation_id='<returned evaluation UUID>'
backend/.venv/bin/codetrace-server evaluations wait "$evaluation_id" --timeout 60 --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations show "$evaluation_id" --data-dir /tmp/codetrace-stage8a2
backend/.venv/bin/codetrace-server evaluations list --status completed --split all --limit 20 --offset 0 --data-dir /tmp/codetrace-stage8a2
```

Service commands use normal discovery/authentication and reject a backend lacking the evaluations capability. `show`/`wait --output NEWPATH` creates a private exclusive 0600 JSON export containing the job and nested result. Existing output destinations are refused. `wait` exits 0 only for completed, 2 for unsuccessful terminal jobs; waiting timeout is an error without cancelling backend work. `cancel UUID`, `retry UUID [--idempotency-key KEY]`, and `delete UUID --yes` expose the lifecycle above. Offline `datasets`, `dataset` and `run` remain direct Python commands without service options. Dashboard/model evaluation controls follow in 8A.3. See the [8A.2 walkthrough](stage-8a-2.md).

## Model evaluations and human judgments (8A.3)

Backend **0.16.0 / API 1 / schema 9** adds three operations (**57 operations / 45 paths**) and extends persistent evaluation submission/results. Capability `evaluation_models` identifies model/subset/judgment support; `evaluations` still identifies the original durable API. Dashboard 0.10.0 requires the newer capability for its evaluation workspace. Offline `evaluations run` retains its deterministic contract.

### Extended POST /api/v1/evaluations

**Address:** `http://127.0.0.1:8765/api/v1/evaluations`. Same write authentication, 64 KiB body and optional Idempotency-Key as above. Example one-case model run:

```json
{
  "dataset_id": "python-review-v1",
  "split": "development",
  "case_ids": ["outside-diff-contract"],
  "provider": "local_model",
  "local_model": {
    "runtime_url": "http://127.0.0.1:11434",
    "local_only": true,
    "model": "qwen2.5-coder:7b",
    "timeout_seconds": 90,
    "max_context_bytes": 8192
  },
  "context": {"mode": "related", "max_related_files": 3},
  "timeout_seconds": 120,
  "expected_sha256": null
}
```

| Field | Contract |
| --- | --- |
| `case_ids` | Default empty list means the entire requested split. At most 100 unique bundled case identifiers, sorted in normalized options. Unknown IDs or IDs outside the split return 422 EVALUATION_CASES_INVALID; duplicates fail validation. Execution retains dataset order. Dataset metadata describes the whole bundle; report cases/metrics/total_cases describe the subset. |
| `provider` / `local_model` | deterministic requires null model options; local_model requires explicit options. Deterministic context must remain the default. No fallback, model download or implicit selection. |
| `local_model.runtime_url` | Exact `http://127.0.0.1:PORT`, port 1024–65535, default 11434. No hostname/redirect/credentials/remote origin. |
| `local_model.local_only` | Required literal true, explicitly confirming caller-configured/trusted runtime with cloud features disabled. Metadata inspection is not process/network attestation. |
| `local_model.model` | Required exact installed tag, 1–128 permitted model-name characters; runtime readiness accepts only supported installed GGUF metadata. |
| `local_model.timeout_seconds` | Strict integer 5–120, default 90, per-case provider deadline including readiness and up to one invalid-output correction retry. |
| `local_model.max_context_bytes` | Strict integer 1024–16384, default 8192, shared serialized source-context budget. |
| `context.mode` / `max_related_files` | diff_only default, diff_ast or related; maximum strict integer 1–5, default 3. Related mode builds only this case's disposable production index. Requested/effective mode may differ. |
| outer `timeout_seconds` | Strict integer 1–300, default 60, for the entire evaluation after queue waiting. Also bounds model awaits; synchronous bounded preparation observes it cooperatively. |

Returns the same **202 EvaluationJob**. Model options, context and nonempty subsets participate in request identity. Default new fields preserve deterministic 0.15.0 key identity. Retry keeps the original subset/model/context/hash and requires readiness again during execution. No readiness check at enqueue reserves or freezes a runtime/model process.

Model reports retain `configuration.local_model`, `context`, `case_ids`, rule LLM001 and context_mode. Each completed case's nullable `reviewer` contains model/tag/digest, runtime_version, context_selection, attempts and available prompt/completion token counts. Context metadata has actual byte counts, hashes/ranges/reasons, requested/effective mode, omissions and optional disposable generation IDs; these IDs are historical metadata, not live service index handles. No model prompt/raw response is retained. Finding prose may quote synthetic source.

Automatic model `true_positives`, `false_positives`, `false_negatives`, `precision`, `recall` and false_positives_per_clean_change are **null**, including per-case quality counts. Location validity, case/issue/clean/ambiguity denominators, completion/failure, skips/no-checks and latency remain structural measurements. `matching_policy=exact_rule_anchor_v1` remains the automatic evaluator identity; it does not match LLM001 to issues. Human scoring uses its separate policy below. `EVALUATION_MODEL_CHANGED` stops later cases after observed digest/runtime drift, with completed-with-errors/failed lifecycle. Invalid output, runtime errors and timeouts appear as safe per-case codes; no partial findings survive failed cases.

### GET /api/v1/evaluations/{evaluation_id}/cases/{case_id}/evidence

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/<UUID>/cases/new-bare-handler/evidence`. **Body/query:** none. **Authentication:** bearer or the existing same-origin session/read proof.

Returns **200 EvaluationEvidence**: `{dataset_sha256, case, files}`. `case` is the original source-free case metadata; `files` has at most five `{path, before, after}` pairs, either side nullable. These are installed synthetic fixture sources, bounded by the existing 64 KiB-per-side and 1 MiB-bundle limits. Only a case with a retained outcome in this selected evaluation can be inspected. The installed bundle must match the original job hash; no arbitrary path or registered repository is read. The source is not written into evaluation history. Render it as untrusted text.

Errors: **404 EVALUATION_NOT_FOUND**; **409 EVALUATION_CASE_UNAVAILABLE** when no retained selected outcome exists; **409 EVALUATION_DATASET_CHANGED** for a changed hash (or dataset loader errors if the original bundle is unavailable); **409 EVALUATION_UNAVAILABLE** for corrupt saved state; 422 malformed UUID/identifier. Historical metadata/reports stay readable when source is unavailable.

### PUT /api/v1/evaluations/{evaluation_id}/cases/{case_id}/judgment

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/<UUID>/cases/new-bare-handler/judgment`. **Query:** none. **Authentication:** bearer or same-origin browser session plus CSRF. **JSON body:**

```json
{
  "expected_revision": 0,
  "decisions": [
    {
      "finding_id": "11111111-1111-4111-8111-111111111111",
      "verdict": "match",
      "issue_id": "swallowed-error"
    }
  ]
}
```

Use actual original finding/issue IDs from the retained job. `expected_revision` is a strict integer >=0: 0 for a never-saved case, otherwise its current revision. `decisions` contains at most 100 entries, exactly one per original finding ID, with no duplicates or missing/extra IDs. Verdict is `match`, `false_positive` or `uncertain`. Only match requires a nonnull case-local expected issue ID; all others require null/omission. Assign each issue at most once; duplicate suggestions require separate false-positive or uncertain decisions. An empty list explicitly judges a case with zero findings. No free-text, label modification or automatic issue matching is accepted.

Only non-ambiguous cases in **completed local_model evaluations**, with completed outcomes, are judgeable. Returns **200 EvaluationJob** containing the immutable original report and current `judgments` plus `judgment_summary`. Saving replaces this case's decisions atomically, increments revision and sets updated_at. Identical content with an old revision still conflicts; after an ambiguous response, read the job before another save. There is no Idempotency-Key or automatic mutation retry for judgments.

`judgments` entries are `{case_id, revision, decisions, updated_at}`. A cleared revision has `decisions:null`. `judgment_summary` is null for deterministic/no-report jobs. For model reports it has policy `human_issue_assignment_v1`, eligible_cases, judged_cases, pending_cases, uncertain_findings, complete and selected known_issues. Quality counts/rates remain null until the evaluation is completed, every selected non-ambiguous case has a judgment and no decision is uncertain. Then TP is distinct assigned issues, FP is explicitly marked findings, FN is all selected known issues minus TP; precision=TP/(TP+FP), recall=TP/known_issues, false_positives_per_clean_change=clean-case FP/selected clean cases. Zero denominators remain null. Ambiguous cases are excluded. These are local judgments against draft labels, not independently reviewed ground truth.

Errors: **409 EVALUATION_NOT_JUDGEABLE** for unsupported lifecycle/provider/ambiguous cases; **409 EVALUATION_JUDGMENT_CONFLICT** for a changed revision; **422 EVALUATION_JUDGMENT_INVALID** for mismatched finding/issue assignments; **413 EVALUATION_REPORT_TOO_LARGE** if the full saved detail plus judgments would exceed 4 MiB. Missing evaluation is 404; unavailable selected outcome/corrupt state is 409; malformed fields/extra keys are 422. Existing 401/403 Origin/CSRF, request-body and safe storage errors apply. Conflicts require a fresh read before reapplying a decision.

### DELETE /api/v1/evaluations/{evaluation_id}/cases/{case_id}/judgment

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/<UUID>/cases/new-bare-handler/judgment?expected_revision=1`. **Body:** none. Required query `expected_revision` integer >=0. **Authentication:** same write policy as PUT.

Returns **200 EvaluationJob**, clears this case from quality scoring, increments its revision and retains a null-decision tombstone to prevent stale edit replay. The report is unchanged; pending counts increase and quality rates become null as needed. This is not a full judgment edit history. It has the same judgeability/revision/existence/size/auth errors as PUT. Full evaluation deletion cascades its judgments/tombstones. Backups and independent exports can retain prior decisions.

## Evaluation comparison (8B)

Backend **0.17.0 / API 1 / schema 9**, dashboard **0.11.0**, extension **0.9.0**. Capability `evaluation_comparison` identifies the new read operation. There are **58 operations / 46 paths**. Existing service commands, offline deterministic evaluation and original reports are unchanged; no migration/dependency or queued comparison job is added.

### GET /api/v1/evaluations/compare

**Address:** `http://127.0.0.1:8765/api/v1/evaluations/compare?baseline_id=<UUID>&candidate_id=<UUID>`. **Authentication:** bearer or the existing same-origin session/read proof. **Body:** none. Required query fields `baseline_id` and `candidate_id` are distinct retained evaluation UUIDs. Order sets the signed delta direction; it need not follow creation time.

Both runs need terminal reports. Completed, failed-with-report and cancelled-with-partial-report results can be inspected. Queued/running work and terminal jobs without reports cannot be compared. Both original source-free manifests (ID/version/hash/labels) and ordered selected case IDs must match. Different subsets are rejected rather than intersected. Saved reader limits and available snapshot hashes must agree. A failed case may have an unavailable hash; each side's actual metadata stays visible. Different request splits selecting identical actual case IDs are allowed and disclosed.

Returns **200 EvaluationComparison**, bounded to **4 MiB**. Both reports and current judgments are read in one SQLite transaction. It does not load the installed dataset, source/Git, runtime/model, current labels or another queue job. No comparison is persisted and no finding prose is returned.

| Field | Meaning |
| --- | --- |
| `format_version`, `comparison_policy` | 1 and `same_cases_and_scoring_v1`. |
| `computed_at`, `dataset` | Observation time and pinned source-free whole-dataset summary, including draft-label limitations/hash. |
| `selected_cases`, `known_issues`, `clean_cases`, `ambiguous_cases` | Full selected denominator, distinct from whole-dataset metadata. |
| `baseline`, `candidate` | ID/lifecycle/report status, original options/backend/policy/times/safe errors, recorded environment, metrics, total duration and selected quality summary. |
| `quality_comparable`, `quality_blockers` | Whether subtraction is eligible. Blockers: baseline_quality_incomplete, candidate_quality_incomplete, different_scoring_methods. |
| `configuration_differences`, `environment_differences` | Names of differing recorded fields; original values remain in each run summary. |
| `structural_deltas`, `quality_deltas` | Typed `{name, baseline, candidate, delta}` numeric/null entries. Delta is candidate−baseline, null when ineligible or either operand undefined. |
| `cases` | One row per selected case, original order: ID/title/split/label/known-issue count/common hash, each side's execution/coverage/duration/saved hash, observed model/digest/runtime/context bytes/effective mode/related count, judgment revision and eligible quality counts. `changed_fields` lists differing coverage/context/count fields; duration alone is omitted. |
| `warnings` | Draft-label/method/subset, observational timing/environment, snapshot freshness and provenance limitations. |

Structural names: completed_cases, failed_cases, cancelled_cases, not_run_cases, findings, skipped_files, no_checks_cases, location_validity, completion_rate, failure_rate, mean_duration_ms, p95_duration_ms and duration_ms. Rates are fractions; duration fields are milliseconds. These describe execution/coverage, not usefulness. Only aggregate timing observations are retained; the recorded OS/architecture do not establish identical hardware, memory pressure or runtime load.

Each run's `quality` has `basis` (deterministic_proxy or human_judgment), `policy` (exact_rule_anchor_v1 or human_issue_assignment_v1), available, pending_cases, uncertain_findings and the six quality fields: true_positives, false_positives, false_negatives, precision, recall, false_positives_per_clean_change. Ineligible quality values stay null. For models, the original automatic metrics remain null even when separate human quality is available. Case quality is withheld unless that run's aggregate quality is available; ambiguous cases remain unscored.

Quality deltas require both quality summaries available and the same policy. Comparing a proxy and fully judged model shows both sides without subtracting them. A cleared judgment's nonzero revision remains visible while the case becomes pending. Later edits/deletion require another comparison; returned revisions/time describe this read only. No semantic matching, automatic winner, ground-truth/causal-effect/statistical-significance claim is made.

Errors: **409 EVALUATION_COMPARISON_SAME_RUN**; **409 EVALUATION_COMPARISON_NO_REPORT** for active jobs/no retained report; **409 EVALUATION_COMPARISON_INPUT_MISMATCH** for different manifests/selections/snapshots/limits; **409 EVALUATION_COMPARISON_UNAVAILABLE** for inconsistent typed execution, duplicate finding identities, finding/case hash mismatch or invalid exact-score assignments/anchors; **409 EVALUATION_UNAVAILABLE** for corrupt retained data/judgments; **404 EVALUATION_NOT_FOUND** for either missing/deleted job; **422** malformed/missing UUID query; **413 RESPONSE_TOO_LARGE** without partial output. Existing authentication/Origin and safe database errors apply.

CLI equivalent, using the running API and reading the private token file automatically:

```sh
backend/.venv/bin/codetrace-server evaluations compare "$baseline_id" "$candidate_id" \
  --output /tmp/codetrace-comparison.json --data-dir /tmp/codetrace-stage8b
```

Optional `--output` creates a new private 0600 JSON export and refuses existing paths/final symlinks. Comparison is a read and has no Idempotency-Key. The CLI requires the evaluation_comparison capability and preserves an explicit allowlist of safe evaluation error codes, with generic error messages. Unrecognized server codes/messages are not echoed. The [8B walkthrough](stage-8b.md) supplies complete submission/wait/comparison and dashboard steps.
