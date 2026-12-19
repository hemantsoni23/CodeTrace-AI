# Third-party notices

CodeTrace's own source is MIT licensed; see the root LICENSE and the copies included in Python distributions and the VSIX. This inventory describes the locked 1.0.0 build, not a transfer of dependency copyrights to CodeTrace. Preserve each distribution's own license/notice files when redistributing it.

## Bundled browser code

| Package | Locked version | License |
| --- | --- | --- |
| React | 19.3.1 | MIT |
| React DOM | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |

Copyright (c) Meta Platforms, Inc. and affiliates. The Vite build copies the **complete installed LICENSE text for each package** to `dashboard_dist/assets/third-party-licenses.txt`, inside the backend wheel/sdist. The dashboard's **Third-party licenses** link serves that file. [React's license](https://github.com/facebook/react/blob/main/LICENSE) is the upstream reference; installed version-specific notices are authoritative for the bundle.

## Python runtime dependencies

These are installed separately by the package manager. Their wheels retain their own license files. The release includes exact runtime constraints; conditional dependencies can vary by platform.

| Package | Locked version | License |
| --- | --- | --- |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| fastapi | 0.165.0 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore2 | 2.16.2 | BSD-3-Clause |
| httpx2 | 2.16.2 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| truststore | 0.10.5 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| uvicorn | 0.54.0 | BSD-3-Clause |

See package metadata at [PyPI](https://pypi.org/) for source repositories and distribution-specific license files. The platform-conditional `httpx2-jsfetch` entry targets Emscripten, outside this desktop release target. Python itself, Git, SQLite, Node.js and uv are external prerequisites, not redistributed by this bundle.

## Editor, development tools and models

The VSIX contains CodeTrace's compiled client and MIT license, with no third-party runtime npm dependencies, Python code, editor binary or model. TypeScript, Vite, Vitest, Playwright/Chromium, axe-core, Ruff, vsce and test-electron are development tools; their locked dependencies and license files remain in their own installations. The automated accessibility scan is a test aid, not accessibility certification.

VS Code is installed separately. Its [source repository](https://github.com/microsoft/vscode/blob/main/LICENSE.txt) is MIT licensed; Microsoft's distributed application has its own [product license](https://code.visualstudio.com/license). Compatible editors need the required VS Code APIs; they are not all individually validated.

Ollama and model weights are **not bundled, installed or downloaded by CodeTrace**. Operators must review the exact runtime/model tag's terms. The previously sampled Qwen2.5-Coder-7B-Instruct family uses [Apache-2.0](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct/blob/main/LICENSE), not CodeTrace's MIT license. This is not a claim that all Qwen sizes/tags or other models share those terms. Model installation alone does not establish local-only execution; confirm the runtime's configuration before enabling it.
