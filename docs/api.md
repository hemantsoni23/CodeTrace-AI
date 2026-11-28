# Local HTTP API v1

Checkpoint 2A implements service lifecycle and local authentication. Start the backend explicitly; the extension still uses its Stage 1 stdio engine. Repository, job, review, dashboard, and database routes are future work.

The listener is `http://127.0.0.1:8765` by default, with a configurable nonprivileged port. Host must exactly match `127.0.0.1:<port>`. There are no proxy/forwarded-header overrides or redirects. `localhost` is not an alternative origin. API version is `1`; the current service version is `0.2.0`.

## Implemented endpoints

| Method and path | Authentication | Result |
| --- | --- | --- |
| `GET /api/v1/health` | Public; foreign origins still rejected | Minimal `service`, `status`, `api_version`; no paths, token, instance ID, database, or model details. |
| `GET /api/v1/status` | Bearer or valid browser session | Instance/version, uptime, capabilities, and explicit unconfigured database/model state. |
| `GET /api/v1/schema` | Bearer or valid browser session | Generated OpenAPI schema and error/security models. |
| `POST /api/v1/session` | Expected Origin plus JSON local token | 201; sets an opaque session cookie and returns CSRF token/remaining lifetime. |
| `POST /api/v1/session/inspect` | Expected Origin plus valid session cookie | Read-only recovery of CSRF token/remaining lifetime; no renewal or mutation. |
| `DELETE /api/v1/session` | Authenticated write | 204; revokes the supplied session and clears the cookie. |
| `POST /api/v1/service/stop` | Authenticated write | Acknowledges `stopping`, then requests graceful shutdown. |

The runtime schema is available through `backend/.venv/bin/codetrace-server schema --data-dir <directory>`. No Swagger UI or public OpenAPI endpoint is enabled. New routes must use the same auth dependencies and error format.

## Authentication and browser requests

Non-browser clients read `access.token` from the configured local service directory and use `Authorization: Bearer <value>`. The CLI reads it directly from the protected file without printing it. The extension token-file setting will be added in its HTTP migration checkpoint. Never send tokens in URLs or put them into a webview or browser storage.

Browser sign-in requires a JSON body with only `token`, and the exact configured `Origin`. Successful sign-in sets `codetrace_session`, scoped to `/api/v1`, HTTP-only and SameSite=Strict. It returns a separate `csrf_token` for memory-only client use. The cookie is not marked Secure because this service deliberately uses loopback HTTP. Sessions expire after one hour by default, are capped at 64 active sessions, and do not survive a backend restart. Re-authenticating rotates and revokes the old session.

All requests with an Origin header must match the configured origin. Cookie-authenticated reads without Origin need `X-CSRF-Token`; this permits a future same-origin browser GET with proof from the sign-in/inspect response. Cookie-authenticated mutations require both the expected Origin and `X-CSRF-Token`. The read-only inspect POST requires the expected Origin and a valid cookie, but no CSRF value, so a page can recover its in-memory CSRF value after reload. It changes neither session ID nor expiry.

Bearer clients may omit Origin and do not need CSRF. An explicitly foreign Origin is rejected even with a valid token. Cross-site/same-site-but-not-same-origin fetch metadata, duplicate security-sensitive headers, and credential query parameters are rejected. CORS is not enabled.

## Errors and limits

Errors use appropriate HTTP status codes and this shape:

```json
{
  "error": {
    "code": "UNAUTHENTICATED",
    "message": "A valid local token or session is required.",
    "request_id": "server-generated-uuid"
  }
}
```

`X-Request-ID` matches the envelope. Incoming IDs are not trusted. Responses are non-cacheable; errors do not echo request bodies, submitted tokens, arbitrary exception text, or tracebacks. Validation errors use a safe generic message. Common codes include `INVALID_HOST`, `ORIGIN_REJECTED`, `ORIGIN_REQUIRED`, `UNAUTHENTICATED`, `CSRF_REJECTED`, `VALIDATION_ERROR`, `REQUEST_TOO_LARGE`, `SESSION_LIMIT`, and `INTERNAL_ERROR`. Unknown routes use `NOT_FOUND`; unsupported methods use `METHOD_NOT_ALLOWED`.

Request bodies are bounded to 64 KiB, including chunked bodies, with a five-second receive deadline. Uvicorn uses one worker, a 64-connection concurrency limit, a 16 KiB incomplete-header limit, and bounded keepalive/graceful-shutdown timeouts. These are conservative settings, not throughput claims. CLI responses are limited to 1 MiB with a two-second socket timeout. Unknown API versions fail the CLI health handshake instead of silently proceeding.

The database and model are `not_configured` in 2A. A healthy service does not mean repository review or model inference is available.
