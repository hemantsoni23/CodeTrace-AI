import faulthandler
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def repository(root: Path) -> None:
    root.mkdir()
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    environment.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(*arguments):
        subprocess.run(
            ["git", "-C", str(root), *arguments],
            env=environment,
            check=True,
            timeout=15,
        )

    git("init", "-q")
    (root / "sample.py").write_text("value = 1\n")
    git("add", "sample.py")
    (root / "sample.py").write_text('value = "<img src=x onerror=alert(1)>"\n')
    (root / "new helper.py").write_text("helper = 3\n")
    (root / "readme.txt").write_text("Unsupported file fixture.\n")
    git("add", "readme.txt")


def main() -> None:
    started = time.monotonic()

    def progress(message):
        print(
            f"[dashboard-fixture +{time.monotonic() - started:.2f}s] {message}",
            flush=True,
        )

    progress("Importing backend and model fixture")
    faulthandler.dump_traceback_later(90)
    try:
        import uvicorn
        from codetrace_backend.app import create_app
        from codetrace_backend.config import Settings

        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend/tests"))
        from model_fixtures import OUTPUT, ModelServer

        with tempfile.TemporaryDirectory(
            prefix="codetrace-dashboard-", dir=os.environ.get("CODETRACE_E2E_TMPDIR")
        ) as temporary:
            root = Path(temporary)
            first, second = root / "first repo", root / "second repo"
            progress("Preparing first Git repository")
            repository(first)
            progress("Preparing second Git repository")
            repository(second)
            fixture = Path(
                os.environ.get("CODETRACE_E2E_FIXTURE", "test-results/workspace.json")
            )
            fixture.parent.mkdir(parents=True, exist_ok=True)
            progress("Starting synthetic local model fixture")
            model_runtime = ModelServer()
            evaluation_runtime = ModelServer()
            evaluation_output = json.loads(json.dumps(OUTPUT))
            evaluation_output["findings"][0]["title"] = "<img src=x onerror=alert(1)>"
            evaluation_runtime.answers = [
                json.dumps(evaluation_output),
                '{"findings":[]}',
            ]
            comparison_runtime = ModelServer()
            comparison_runtime.answers = ['{"findings":[]}']
            try:
                fixture.write_text(
                    json.dumps(
                        {
                            "first": str(first),
                            "second": str(second),
                            "model_runtime": model_runtime.origin,
                            "model_tag": "fixture-code:1",
                            "evaluation_runtime": evaluation_runtime.origin,
                            "comparison_runtime": comparison_runtime.origin,
                        }
                    )
                )
                settings = Settings(
                    root / "state",
                    port=int(os.environ.get("CODETRACE_E2E_PORT", "8899")),
                )

                def ready():
                    faulthandler.cancel_dump_traceback_later()
                    progress("Database and worker initialized; starting HTTP listener")

                progress("Initializing backend database and worker")
                uvicorn.run(
                    create_app(settings, "e" * 43, on_ready=ready),
                    host="127.0.0.1",
                    port=settings.port,
                    access_log=False,
                    proxy_headers=False,
                    log_level="info",
                )
            finally:
                model_runtime.close()
                evaluation_runtime.close()
                comparison_runtime.close()
    finally:
        faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
