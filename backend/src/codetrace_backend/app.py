import asyncio
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware

from . import __version__
from .auth import COOKIE_NAME, AuthManager, BrowserSession
from .boundary import RequestBoundary, error_response
from .comparison import ComparisonService, comparison_router
from .config import Settings
from .dashboard import mount_dashboard
from .errors import ServiceError
from .evaluation.service import EvaluationService, evaluation_router
from .history import HistoryStore, history_router
from .indexing.service import IndexService, index_router
from .jobs_store import JobStore
from .local_runtime import LocalRuntime
from .provenance.service import ProvenanceService, provenance_router
from .repositories import RepositoryService, repository_router
from .reviews import ReviewService, ReviewWorker, review_router
from .schemas import (
    ErrorResponse,
    Health,
    ProviderReadiness,
    RuntimeProbe,
    ServiceStatus,
    SessionCreate,
    SessionResult,
    StopResult,
)
from .storage import Database


@dataclass(frozen=True)
class Principal:
    kind: str
    session: BrowserSession | None = None


def create_app(
    settings: Settings,
    token: str,
    *,
    instance_id: str | None = None,
    shutdown: Callable[[], None] | None = None,
    on_ready: Callable[[], None] | None = None,
    dashboard_directory: Path | None = None,
    start_review_worker: bool = True,
) -> FastAPI:
    auth = AuthManager(token, settings)
    instance = instance_id or str(uuid4())
    started = time.monotonic()
    database = Database(settings.database_file)
    repositories = RepositoryService(database)
    jobs = JobStore(database)
    worker = ReviewWorker(jobs, repositories)
    reviews = ReviewService(jobs, repositories, worker)
    indexes = IndexService(worker.index_store, repositories, worker)
    evaluations = EvaluationService(worker.evaluation_store, worker)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await asyncio.to_thread(database.initialise)
        await worker.start(enabled=start_review_worker)
        try:
            if on_ready:
                on_ready()
            yield
        finally:
            await worker.close()
            auth.sessions.clear()

    app = FastAPI(
        title="CodeTrace local API",
        version=__version__,
        servers=[{"url": settings.origin, "description": "Configured local CodeTrace service"}],
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        middleware=[Middleware(RequestBoundary, settings=settings)],
        responses={
            status: {"model": ErrorResponse}
            for status in (400, 401, 403, 404, 405, 408, 409, 413, 422, 429, 500, 503)
        },
    )
    app.state.review_worker = worker
    app.state.review_service = reviews
    app.state.index_service = indexes
    app.state.evaluation_service = evaluations

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, exc: ServiceError):
        return error_response(exc.code, exc.message, exc.status, request.state.request_id)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return error_response(
            "VALIDATION_ERROR", "Invalid request body or parameters.", 422, request.state.request_id
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        code = (
            "NOT_FOUND"
            if exc.status_code == 404
            else "METHOD_NOT_ALLOWED"
            if exc.status_code == 405
            else "HTTP_ERROR"
        )
        message = (
            "Endpoint not found." if exc.status_code == 404 else "This request is not supported."
        )
        return error_response(code, message, exc.status_code, request.state.request_id)

    def expected_origin(request: Request) -> None:
        if request.headers.get("origin") != settings.origin:
            raise ServiceError("ORIGIN_REQUIRED", "A same-origin browser request is required.", 403)

    async def authenticate(request: Request) -> Principal:
        authorization = request.headers.get("authorization")
        if authorization is not None:
            parts = authorization.split(" ")
            if len(parts) != 2 or parts[0].lower() != "bearer" or not auth.valid_token(parts[1]):
                raise ServiceError(
                    "UNAUTHENTICATED", "A valid local token or session is required.", 401
                )
            return Principal("token")
        session = auth.session(request.cookies.get(COOKIE_NAME))
        if request.headers.get("origin") is None and not auth.valid_csrf(
            session, request.headers.get("x-csrf-token")
        ):
            raise ServiceError(
                "ORIGIN_REQUIRED",
                "Cookie requests need the expected Origin or a session CSRF header.",
                403,
            )
        return Principal("session", session)

    async def authenticate_write(
        request: Request, principal: Principal = Depends(authenticate)
    ) -> Principal:
        if principal.kind == "session":
            expected_origin(request)
            if not auth.valid_csrf(principal.session, request.headers.get("x-csrf-token")):
                raise ServiceError("CSRF_REJECTED", "A valid session CSRF header is required.", 403)
        return principal

    def session_result(session: BrowserSession) -> SessionResult:
        return SessionResult(
            csrf_token=session.csrf_token,
            expires_in=max(0, int(session.expires_at - time.monotonic())),
        )

    @app.get("/api/v1/health", response_model=Health, tags=["service"])
    async def health():
        return Health()

    @app.get("/api/v1/status", response_model=ServiceStatus, tags=["service"])
    async def status(principal: Principal = Depends(authenticate)):
        storage_status = await asyncio.to_thread(database.status)
        return ServiceStatus(
            service_version=__version__,
            instance_id=instance,
            uptime_seconds=max(0, int(time.monotonic() - started)),
            capabilities=[
                "evaluation_comparison",
                "evaluation_models",
                "evaluations",
                "comparison",
                "adapter_inspection",
                "provenance",
                "context",
                "search",
                "indexing",
                "local_model",
                "service",
                "sessions",
                "repositories",
                "changes",
                "reviews",
                "jobs",
                "history",
                "feedback",
                "retention",
            ],
            review_worker="unavailable"
            if worker.unavailable
            else "running"
            if worker.current_job
            else "idle",
            **storage_status,
        )

    @app.post("/api/v1/session", response_model=SessionResult, status_code=201, tags=["session"])
    async def sign_in(payload: SessionCreate, request: Request, response: Response):
        expected_origin(request)
        if not auth.valid_token(payload.token.get_secret_value()):
            raise ServiceError("UNAUTHENTICATED", "The local token is invalid.", 401)
        session_id, session = auth.issue_session(request.cookies.get(COOKIE_NAME))
        response.set_cookie(
            COOKIE_NAME,
            session_id,
            max_age=settings.session_ttl,
            httponly=True,
            samesite="strict",
            secure=False,
            path="/api/v1",
        )
        return session_result(session)

    @app.post("/api/v1/session/inspect", response_model=SessionResult, tags=["session"])
    async def inspect_session(request: Request):
        expected_origin(request)
        return session_result(auth.session(request.cookies.get(COOKIE_NAME)))

    @app.delete("/api/v1/session", status_code=204, tags=["session"])
    async def sign_out(request: Request, principal: Principal = Depends(authenticate_write)):
        if session_id := request.cookies.get(COOKIE_NAME):
            auth.revoke(session_id)
        response = Response(status_code=204)
        response.delete_cookie(COOKIE_NAME, path="/api/v1", httponly=True, samesite="strict")
        return response

    @app.get("/api/v1/schema", tags=["service"])
    async def schema(principal: Principal = Depends(authenticate)):
        return app.openapi()

    @app.post("/api/v1/service/stop", response_model=StopResult, tags=["service"])
    async def stop(
        background_tasks: BackgroundTasks, principal: Principal = Depends(authenticate_write)
    ):
        if shutdown is None:
            raise ServiceError(
                "SHUTDOWN_UNAVAILABLE", "Shutdown is unavailable in this embedded instance.", 409
            )

        async def stop_after_response():
            shutdown()

        background_tasks.add_task(stop_after_response)
        return StopResult()

    @app.post(
        "/api/v1/providers/local-model/inspect",
        response_model=ProviderReadiness,
        tags=["providers"],
        dependencies=[Depends(authenticate_write)],
    )
    async def inspect_provider(payload: RuntimeProbe):
        try:
            return await LocalRuntime(payload.runtime_url).inspect(payload.model)
        except TimeoutError as error:
            raise ServiceError(
                "MODEL_TIMEOUT", "Local runtime readiness deadline expired.", 504
            ) from error

    app.include_router(repository_router(repositories, authenticate, authenticate_write))
    app.include_router(review_router(reviews, authenticate, authenticate_write))
    app.include_router(history_router(HistoryStore(database), authenticate, authenticate_write))
    app.include_router(comparison_router(ComparisonService(database), authenticate))
    app.include_router(index_router(indexes, authenticate, authenticate_write))
    app.include_router(evaluation_router(evaluations, authenticate, authenticate_write))
    app.include_router(
        provenance_router(
            ProvenanceService(database, repositories), authenticate, authenticate_write
        )
    )
    mount_dashboard(app, dashboard_directory)
    generated_schema = app.openapi

    def openapi():
        if app.openapi_schema is None:
            result = generated_schema()
            result["components"]["securitySchemes"] = {
                "LocalToken": {"type": "http", "scheme": "bearer"},
                "LocalSession": {"type": "apiKey", "in": "cookie", "name": COOKIE_NAME},
            }
            for path, operations in result["paths"].items():
                for method, operation in operations.items():
                    if path == "/api/v1/health" or (path == "/api/v1/session" and method == "post"):
                        continue
                    operation["security"] = (
                        [{"LocalSession": []}]
                        if path.endswith("/inspect")
                        else [{"LocalToken": []}, {"LocalSession": []}]
                    )
            app.openapi_schema = result
        return app.openapi_schema

    app.openapi = openapi
    return app
