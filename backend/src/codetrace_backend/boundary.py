import asyncio
import logging
from urllib.parse import parse_qs
from uuid import uuid4

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import Settings
from .dashboard import DASHBOARD_CSP
from .errors import ServiceError

log = logging.getLogger(__name__)
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


def error_response(code: str, message: str, status: int, request_id: str) -> JSONResponse:
    headers = {**SECURITY_HEADERS, "X-Request-ID": request_id}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        {"error": {"code": code, "message": message, "request_id": request_id}},
        status_code=status,
        headers=headers,
    )


class RequestBoundary:
    def __init__(self, app: ASGIApp, settings: Settings):
        self.app, self.settings = app, settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        response_started = False

        async def send_headers(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                headers = {
                    key.lower().encode(): value.encode() for key, value in SECURITY_HEADERS.items()
                }
                if scope["path"] == "/" or scope["path"].startswith("/assets/"):
                    headers[b"content-security-policy"] = DASHBOARD_CSP.encode()
                    headers[b"cross-origin-resource-policy"] = b"same-origin"
                headers[b"x-request-id"] = request_id.encode()
                message["headers"] = [
                    (k, v) for k, v in message["headers"] if k.lower() not in headers
                ] + list(headers.items())
            await send(message)

        try:
            self.validate_headers(scope)
            body = bytearray()
            async with asyncio.timeout(5):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body.extend(message.get("body", b""))
                    if len(body) > self.settings.max_body_bytes:
                        raise ServiceError(
                            "REQUEST_TOO_LARGE", "Request body exceeds the service limit.", 413
                        )
                    if not message.get("more_body", False):
                        break
            sent = False

            async def replay():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self.app(scope, replay, send_headers)
        except ServiceError as exc:
            response = error_response(exc.code, exc.message, exc.status, request_id)
            response.headers["Connection"] = "close"
            await response(scope, receive, send)
        except TimeoutError:
            response = error_response(
                "REQUEST_TIMEOUT", "Request body was not received in time.", 408, request_id
            )
            response.headers["Connection"] = "close"
            await response(scope, receive, send)
        except Exception as exc:
            log.error("Unhandled API failure (%s)", type(exc).__name__)
            if not response_started:
                await error_response(
                    "INTERNAL_ERROR",
                    "The service could not complete this request.",
                    500,
                    request_id,
                )(scope, receive, send)

    def validate_headers(self, scope: Scope) -> None:
        headers: dict[bytes, bytes] = {}
        unique = {
            b"host",
            b"origin",
            b"authorization",
            b"cookie",
            b"x-csrf-token",
            b"content-length",
            b"idempotency-key",
        }
        for key, value in scope["headers"]:
            key = key.lower()
            if key in unique and key in headers:
                raise ServiceError(
                    "INVALID_HEADERS", "Duplicate security-sensitive headers are not accepted."
                )
            headers[key] = value
        if headers.get(b"host") != self.settings.authority.encode():
            raise ServiceError("INVALID_HOST", "Use the configured 127.0.0.1 service address.")
        origin = headers.get(b"origin")
        if origin is not None and origin != self.settings.origin.encode():
            raise ServiceError("ORIGIN_REJECTED", "The request origin is not allowed.", 403)
        if headers.get(b"sec-fetch-site") not in {None, b"same-origin", b"none"}:
            raise ServiceError(
                "ORIGIN_REJECTED", "Cross-site browser requests are not allowed.", 403
            )
        if b"content-length" in headers:
            try:
                length = int(headers[b"content-length"])
            except ValueError as exc:
                raise ServiceError("INVALID_HEADERS", "Invalid Content-Length header.") from exc
            if length < 0:
                raise ServiceError("INVALID_HEADERS", "Invalid Content-Length header.")
            if length > self.settings.max_body_bytes:
                raise ServiceError(
                    "REQUEST_TOO_LARGE", "Request body exceeds the service limit.", 413
                )
        try:
            query = parse_qs(scope.get("query_string", b"").decode("ascii"), max_num_fields=32)
        except (ValueError, UnicodeError) as exc:
            raise ServiceError("INVALID_QUERY", "Invalid query parameters.") from exc
        if any(
            key.lower() in {"token", "access_token", "api_key", "authorization", "csrf_token"}
            for key in query
        ):
            raise ServiceError("CREDENTIALS_IN_URL", "Credentials must not be sent in URLs.")
