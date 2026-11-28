# Stage 2A: try the local service

This checkpoint provides a standalone local backend, health/status/schema endpoints, local authentication and browser-session contracts, and CLI lifecycle control. It does not read or register a repository yet.

## Setup and start

Prerequisites: macOS/POSIX, Python 3.11+, and [uv](https://docs.astral.sh/uv/getting-started/installation/). From the project root:

```sh
sh scripts/setup-backend.sh
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-stage2a
```

Keep that terminal open. The command prints the loopback address and token-file **path**, not the token value. The service creates a private directory, a 0600 token, and discovery metadata. It requires no model or repository.

In a second terminal, from the same project directory:

```sh
backend/.venv/bin/codetrace-server health --data-dir /tmp/codetrace-stage2a
backend/.venv/bin/codetrace-server health --public --data-dir /tmp/codetrace-stage2a
backend/.venv/bin/codetrace-server schema --data-dir /tmp/codetrace-stage2a
```

Detailed health should show API version `1`, service version `0.2.0`, an instance ID, and `service`/`sessions` capabilities. Database and model are `not_configured`. Public health returns only CodeTrace identity, readiness, and API version. The schema command reads the private token automatically.

You can also open [minimal public health](http://127.0.0.1:8765/api/v1/health) in a browser. There is no dashboard or interactive API explorer yet. Opening `/api/v1/status` directly without authentication should return a structured 401 error.

## Stop and failure checks

```sh
backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-stage2a
```

The first terminal should exit cleanly. Health then returns `SERVICE_UNAVAILABLE`; `service.json` is removed, while the reusable private token remains. Start again to get a new instance ID. Browser sessions from the previous process are invalidated.

| Action | Expected result |
| --- | --- |
| Start twice using the same data directory | Second command exits with `SERVICE_ALREADY_RUNNING`. |
| Start another data directory on the occupied port | `PORT_IN_USE`, with a suggestion to choose another port. |
| Use `start --port 8877` | Health/stop discover that port from `service.json` when using the same data directory. |
| Call detailed status without credentials | 401 `UNAUTHENTICATED`; no sensitive details. |
| Send an unexpected Origin or Host | Structured rejection, without CORS permission. |
| Use a broadly readable token file | CLI rejects it; restore 0600 permissions while the service is stopped. |

Browser token/session/CSRF flows are exercised in the automated API suite and documented in [the API contract](api.md). The future dashboard will provide that sign-in UI. Avoid placing token values into shell arguments, screenshots, URLs, or history.

## Automated checks

```sh
backend/.venv/bin/ruff check backend
backend/.venv/bin/ruff format --check backend
backend/.venv/bin/python -m unittest discover -s backend/tests -v
```

Tests use temporary private directories and loopback ports. They cover real subprocess start/stop, discovery, port/lock conflicts, crash/restart, token secrecy in output, and API/session/CSRF boundaries. Environments that forbid local listening sockets must grant that capability for the lifecycle tests. No repository is registered or executed.

Suggested commit message: `feat: add authenticated local service foundation`.

Next checkpoint, **2B**, adds migrations and explicit repository registration/change routes behind this API. Stage 1's editor workflow remains independently runnable until the later HTTP-client migration.
