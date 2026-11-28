# Same-origin dashboard

Status: accepted for checkpoint 3A.

Use React 19, TypeScript 5, and Vite 8 for a static browser client. Dependencies are locked in `dashboard/package-lock.json`. Node 22.12+ is required by the build/test tooling; Node 22 LTS is the CI baseline. No server rendering or frontend application server is needed.

Vite writes assets into the backend package's ignored `dashboard_dist/` directory. The backend serves only the HTML shell and `/assets/`; unknown API/document paths remain errors. Builds happen explicitly during setup. The API is usable without a frontend build, while `/` gives an actionable 503. The documented installation currently uses this source checkout and editable Python packages; standalone wheel/release distribution remains later work.

Serve development builds from the same backend origin too: `vite build --watch` plus a page refresh. This avoids CORS exceptions, a proxy with rewritten Origin, and WebSocket/inline-script exceptions in CSP. The tradeoff is explicit reload instead of hot module replacement.

The existing token exchange and session inspection supply an HTTP-only cookie and memory-only CSRF. The token is never written to browser storage or added to a URL/header by the dashboard. CSRF is sent on authenticated reads as well as writes, matching browser requests that omit Origin on GET. Session expiry discards the workspace. Fetch timeouts, cancellation, and snapshot preconditions prevent silent reuse of stale source.

Generate browser types from backend OpenAPI with `openapi-typescript` and check drift in CI. The export script constructs the app with disposable settings, starts no listener, and reads no real token or repository. Backend tests validate HTTP boundaries; Vitest/Testing Library exercise the API client and stateful components; Playwright exercises the built dashboard against the actual local API and disposable Git fixtures.

References checked: [React client roots](https://react.dev/reference/react-dom/client/createRoot), [Vite setup and Node support](https://vite.dev/guide/), [Vite builds](https://vite.dev/guide/build), [Starlette static files](https://starlette.dev/staticfiles/), [OpenAPI TypeScript](https://openapi-ts.dev/node), and [Playwright web servers](https://playwright.dev/docs/test-webserver).
