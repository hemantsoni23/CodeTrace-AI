# Shared review clients and checked evidence

Status: accepted for checkpoint 4B.

Use the existing submit/list/detail/cancel/retry API in both clients. Persisted backend job/finding IDs are the shared identity; neither client runs rules or keeps another review database. The browser uses the existing same-origin cookie/CSRF flow; VS Code uses its private bearer file and canonical workspace matching. No new endpoint or schema migration is needed.

Poll only the selected pending job, with one second between completed requests. Abort/ignore obsolete requests on selection, workspace, session, or connection changes. Stop on an error and offer explicit refresh/reconnect. Never automatically repeat a mutation. Preserve submission/retry idempotency keys for unchanged ambiguous attempts in the current mounted/connected client, and advise refreshing recent reviews after a lost response.

Show the latest 20 jobs and allow opening retained jobs by UUID. Dashboard `#review=UUID` links contain no authentication material and resolve the repository context without modifying shared selection. The editor rejects jobs from other registrations. Filtered history, feedback, retention, and deletion remain 4C.

Keep VS Code native: a Reviews tree for status/findings and a read-only text document for metadata, limitations, skips, and finding details. Render browser findings/source as escaped React text. Unknown provenance remains unknown. A completed job, zero warnings, and finish-time freshness are not safety or live-freshness guarantees.

Evidence is ephemeral: reload the completed job, require finding membership, fetch its scope with the stored fingerprint and complete explicit path selection, then check repository/scope/hash/path/after-side line bounds and overlap with added lines. VS Code additionally validates the local path before opening read-only snapshot source. A changed snapshot returns a stale error while preserving finding metadata. Already opened views remain historical; source is never reconstructed from a changed file as if it were original evidence.

References checked: [React effect cleanup and response races](https://react.dev/reference/react/useEffect), [VS Code tree views](https://code.visualstudio.com/api/extension-guides/tree-view), and [VS Code virtual documents](https://code.visualstudio.com/api/extension-guides/virtual-documents).
