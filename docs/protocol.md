# Engine protocol v1 — Stage 1

This documents the current extension's stdio prototype only. A separate versioned loopback [HTTP API](api.md) now implements 2A service/authentication endpoints. Repository routes follow in 2B and extension transport migration in 3B; see the [stage plan](stages.md). The current extension package continues to use this protocol independently of the backend.

Transport is UTF-8 newline-delimited JSON over local stdio. Stdout contains protocol messages only; diagnostics use stderr. Lines are capped at 4 MiB. An oversized request receives an error and ends the session; the extension terminates an engine emitting malformed or oversized output.

After validating the workspace, startup emits `{"type":"ready","protocol_version":1,"engine_version":"0.1.0"}`. The extension allows 10 seconds for startup and rejects unsupported versions. A startup failure emits `engine.error` and exits.

Requests have `type: "request"`, a nonempty string `id` of at most 128 characters, a `method`, and object `params`. Responses echo the ID with either `result` or `error: {code, message}`. IDs cannot be reused during the same process; restart after 10,000 requests. Raw malformed requests without a usable ID receive an error with a null ID. The extension always sends valid IDs.

| Method | Params | Result |
| --- | --- | --- |
| `engine.health` | `{}` | Protocol/engine versions |
| `workspace.inspect` | `{}` | Canonical root, opaque workspace ID, display name, branch |
| `changes.list` | `scope`, optional untracked `paths` | Ephemeral before/after text, diff, hunks, skip reasons, fingerprints, untracked candidates |
| `engine.shutdown` | `{}` | Shutdown acknowledgement followed by process exit |

Scope is `staged`, `unstaged`, or `untracked`. Untracked scope requires explicit paths; path filtering is not accepted for staged/unstaged scope. Required fields and enum values are checked; extra fields are ignored. The process cannot switch its workspace through a request.

Changed ranges use one-based old/new start positions with line counts. A zero count indicates no lines on that side; a deletion must not be treated as a current-file location. The extension converts valid source-line coordinates to zero-based editor positions.

Git commands have a 15-second timeout; extension requests default to 20 seconds. Source is bounded to 20 Python files, 512 KiB per file, and 200 KiB of combined before/after text per scope. Skips are explicit. Shutdown closes stdin and terminates a child that does not exit promptly. Crashes reject pending requests; restart is manual.

Review, history, feedback, provider, and provenance methods are not exposed in this checkpoint.
