from pathlib import Path

from fastapi import FastAPI
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

from .errors import ServiceError

DASHBOARD_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


def mount_dashboard(app: FastAPI, directory: Path | None = None) -> None:
    directory = directory or Path(__file__).parent / "dashboard_dist"

    @app.get("/", include_in_schema=False)
    async def dashboard():
        index = directory / "index.html"
        if not index.is_file() or index.is_symlink():
            raise ServiceError(
                "DASHBOARD_NOT_BUILT",
                "Build the dashboard with sh scripts/setup-dashboard.sh, then restart the service.",
                503,
            )
        return FileResponse(index)

    if (directory / "assets").is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=directory / "assets"),
            name="dashboard-assets",
        )
