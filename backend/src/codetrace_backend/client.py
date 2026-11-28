import http.client
import json

from . import API_VERSION
from .config import Settings
from .errors import ServiceError


class LocalClient:
    def __init__(self, settings: Settings, token: str | None = None):
        self.settings, self._token = settings, token

    def request(self, method: str, path: str) -> dict:
        connection = http.client.HTTPConnection("127.0.0.1", self.settings.port, timeout=2)
        headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}
        try:
            connection.request(method, path, headers=headers)
            response = connection.getresponse()
            encoded = response.read(1024 * 1024 + 1)
            if len(encoded) > 1024 * 1024:
                raise ServiceError(
                    "INVALID_API_RESPONSE", "Service response exceeds the client limit."
                )
            payload = json.loads(encoded)
            if not isinstance(payload, dict):
                raise ValueError("Expected object")
            if not 200 <= response.status < 300:
                error = payload.get("error", {})
                code = error.get("code") if isinstance(error, dict) else None
                allowed = {
                    "UNAUTHENTICATED",
                    "ORIGIN_REJECTED",
                    "REQUEST_TOO_LARGE",
                    "SHUTDOWN_UNAVAILABLE",
                }
                raise ServiceError(
                    code if code in allowed else "API_REQUEST_FAILED",
                    "The local service rejected the request. Check the token file and API version.",
                )
            return payload
        except (OSError, http.client.HTTPException) as exc:
            raise ServiceError(
                "SERVICE_UNAVAILABLE",
                "The local service is unavailable. Start it or check its configured port.",
            ) from exc
        except (ValueError, UnicodeError) as exc:
            raise ServiceError(
                "INVALID_API_RESPONSE", "The local service returned an invalid response."
            ) from exc
        finally:
            connection.close()

    def health(self) -> dict:
        payload = self.request("GET", "/api/v1/health")
        if payload.get("service") != "codetrace" or payload.get("status") != "ready":
            raise ServiceError(
                "WRONG_SERVICE", "This port is not serving a ready CodeTrace instance."
            )
        if type(payload.get("api_version")) is not int or payload["api_version"] != API_VERSION:
            raise ServiceError(
                "API_VERSION_UNSUPPORTED", "The service API version is incompatible with this CLI."
            )
        return payload
