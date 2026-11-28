# Setup

Development requires Python 3.11+, Git, Node.js 22+, and VS Code 1.95+. Initial verification targets macOS. Remote and virtual workspaces are unsupported.

Run `sh scripts/setup-dev.sh` from the project root. It checks Python, installs the locked development dependencies, copies the engine/license into the extension build, and compiles TypeScript. The runtime engine uses only Python's standard library.

For a repeatable first run, follow the [Stage 1 walkthrough](stage-1.md). For your own repository, launch **Run CodeTrace** with F5 and open its repository root in the development window. Run **CodeTrace: Open Local Review**. Multi-root windows ask which local folder to inspect.

| Setting | Default | Purpose |
| --- | --- | --- |
| `codetrace.pythonPath` | `python3` | Python 3.11+ executable; an absolute path is supported. No shell or `~` expansion. |
| `codetrace.exclusions` | `[]` | Additional path/component glob exclusions. Default sensitive/generated-file exclusions remain active. |

Python Path is a machine setting. Run **CodeTrace: Restart Engine** after changing either setting. No process is launched in an untrusted workspace. Trust the selected folder only if you intend to allow its local tooling to run.

Package with `npm --prefix extension run package`, then use **Install from VSIX** in VS Code. Packaging includes the engine and MIT license, but not Python or development dependencies. It does not publish the extension or install anything into your normal editor profile.

If the engine cannot start, check the **CodeTrace** output channel, interpreter setting, and Python version. If the folder is not the repository root, reopen the root. Process crashes require an explicit restart. Unsupported files show their skip reason in the tree.
