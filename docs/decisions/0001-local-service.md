# Local service foundation

Status: accepted for checkpoint 2A.

The platform needs one local API for the dashboard, editor, and CLI. The existing stdio extension remains usable while that service is introduced. Repository registration and database migrations belong to 2B; HTTP migration of the editor belongs to 3B.

## Choices

Use FastAPI with Pydantic request/response schemas and Uvicorn, running one foreground process on `127.0.0.1`. Generate an authenticated OpenAPI contract from the same schemas. Use lifespan hooks for service discovery and session cleanup, with stable error envelopes and server-generated request IDs. The CLI uses the standard-library HTTP client so proxies, redirects, and implicit dependency installation do not affect service control.

Use uv for a locked backend environment and Ruff for backend formatting/import/error checks. The lock includes the development test client, HTTPX2, required by the installed Starlette test harness. Runtime clients do not depend on the test harness. Test service lifecycle over actual temporary loopback ports, alongside in-process API and filesystem tests.

For the future dashboard, select React with TypeScript and Vite as a static browser client served by this backend. Versions will be locked when 3A starts. Server-side rendering and a second application server are unnecessary for the local dashboard workflow. No dashboard code is included in 2A.

A local token is generated once and stored in a user-owned 0600 file inside a 0700 directory. CLI/editor clients will send it as a bearer credential. Browser sign-in exchanges it for an opaque HTTP-only, SameSite=Strict session cookie. Sessions and their CSRF secrets stay in server memory, expire after one hour by default, and are invalidated on restart. Only session ID hashes are used as store keys; the access-token comparison also uses a digest.

Cookie writes require the expected Origin and a session CSRF header. Cookie reads without Origin require the same CSRF header as token proof. A read-only same-origin `POST /api/v1/session/inspect` lets a future page restore the CSRF value after reload; it never renews or mutates the session. This keeps ordinary browser GET calls usable without relaxing origin requirements on mutations. Non-browser bearer requests can omit Origin, but an explicitly foreign Origin is always rejected.

The first service uses HTTP loopback, so its cookie has no Secure flag. Restrictive local files, origin/host checks, SameSite cookies, and CSRF protection do not defend against malware running as the same user. Do not expose this service through a proxy, tunnel, or public listener.

The process holds a filesystem lock rather than trusting a PID file. Discovery contains a port and instance ID, not credentials. The CLI requests shutdown over the authenticated API and never signals a stored PID. Abrupt exit leaves discovery metadata, but releases the operating-system lock; a subsequent explicit start replaces stale discovery. The token survives until manually removed while the service is stopped.

## Consequences

- The extension's Python stdio mode and the new backend are separate during migration. No backend repository access exists yet, and no review state is duplicated.
- Authentication/session state is local and bounded; there is no account system or persistent browser-session table.
- Database/model health is reported as `not_configured` until those capabilities exist.
- Initial process-lock/file-permission support targets macOS/POSIX; Windows is not yet supported by the backend.
- The API does not enable public interactive docs, permissive CORS, token URLs, or credential/body access logs. The CLI can print the authenticated schema.

References checked for these choices: [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/), [FastAPI tests](https://fastapi.tiangolo.com/tutorial/testing/), [Starlette test client](https://starlette.dev/testclient/), [Uvicorn settings](https://uvicorn.dev/settings/), [uv locking](https://docs.astral.sh/uv/concepts/projects/sync/), [React application setup](https://react.dev/learn/creating-a-react-app), and [Vite](https://vite.dev/guide/).
