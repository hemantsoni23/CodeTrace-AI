# Contributing

Use Python 3.11+, Git, Node.js 22.12+ and uv. Run the three setup scripts in the README. Development state, tokens, generated assets, VSIX files, release bundles and agent planning files are ignored; never include real repository contents or credentials in fixtures.

Keep business logic in backend services and the Git reader. Clients share API contracts and persisted IDs. Preserve explicit repository trust, checked source access, bounded work, cooperative cancellation and unknown provenance. Add focused unit/integration coverage for meaningful behavior; browser/native tests should exercise user-visible workflows rather than repeat implementation details.

```sh
npm --prefix dashboard run api:generate
sh scripts/check-project.sh --browser
npm --prefix extension run test:vertical
```

Regenerate the contract only when backend metadata/schema changes. Install Chromium once from `dashboard/` with `npx playwright install chromium`. Native tests download the pinned test editor when absent and use an isolated profile; they do not use normal editor settings or real models. Set `CODETRACE_VSCODE_EXECUTABLE` to a compatible cached executable if needed; `CODETRACE_VSIX` tests an already built package.

Update README/setup/API/privacy/evaluation/architecture docs when behavior changes. Historical stage guides describe the versions they tested; current instructions live in README/setup and release docs. Keep comments focused on non-obvious constraints. Explain a change's trigger, behavior and relevant validation in its PR. Project code is MIT licensed; preserve third-party notices. Publishing/tagging is a separate owner decision.
