# Editor as an HTTP client

Status: accepted for checkpoint 3B.

The editor now connects to the same explicit loopback service as the dashboard and CLI. It makes read-only API requests and matches its trusted local workspace to an existing canonical registration. It does not silently register a root, change shared active selection, start a service, or own shutdown.

Use Node's HTTP client with a fixed numeric loopback host, validated port, no redirect handling, and one-use connections. This avoids environment proxy behaviour and keeps the client usable in the declared VS Code runtime. Requests have a total 30-second deadline and a 4 MiB response cap. Credential-file reads are bounded, reject symlinks/non-regular files, and check user ownership/private file and parent-directory permissions. No raw response error text is logged or shown.

Share generated models at `contracts/api.d.ts` between the dashboard and extension. The extension independently validates response identity/shape/version, verifies the service instance before inspection, and validates paths/ranges locally. Metadata feeds the tree; source is fetched when selected, with the tracked snapshot fingerprint as a precondition. Refresh/connection generations discard late results, while explicit reconnect recovers after restart.

Retire the stdio client, Python launcher/dispatcher/CLI, and protocol-only tests after HTTP parity succeeds. Keep the shared `engine/` library for backend Git/path/snapshot logic. Packaging contains no Python engine or credential; setup copies only the license and builds TypeScript. The old Python Path/exclusion settings and Restart Engine command are superseded by service/token settings, backend registration configuration, and Reconnect to Backend.

Tests separate transport/credential boundaries, actual backend and cookie-client parity, and real editor behaviour. The host harness owns a disposable backend solely for testing and confirms it remains ready after the editor exits. Installed-package smoke uses a disposable extension directory/profile. Minimum-version, full multi-root/trust UX, browser-engine, and accessibility/theme matrices remain release work.

References checked: [VS Code workspace trust](https://code.visualstudio.com/api/extension-guides/workspace-trust), [VS Code tree views](https://code.visualstudio.com/api/extension-guides/tree-view), and [Node HTTP](https://nodejs.org/api/http.html).
