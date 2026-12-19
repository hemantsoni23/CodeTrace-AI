import http.client
import json

from . import API_VERSION
from .config import Settings
from .errors import ServiceError


class LocalClient:
    def __init__(self, settings: Settings, token: str | None = None):
        self.settings, self._token = settings, token

    def request(
        self,
        method: str,
        path: str,
        *,
        payload: dict | None = None,
        timeout: float = 2,
        response_limit: int = 1024 * 1024,
        idempotency_key: str | None = None,
    ) -> dict:
        connection = http.client.HTTPConnection("127.0.0.1", self.settings.port, timeout=timeout)
        headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            if payload is None:
                connection.request(method, path, headers=headers)
            else:
                headers["Content-Type"] = "application/json"
                connection.request(method, path, body=json.dumps(payload), headers=headers)
            response = connection.getresponse()
            encoded = response.read(response_limit + 1)
            if len(encoded) > response_limit:
                raise ServiceError(
                    "INVALID_API_RESPONSE", "Service response exceeds the client limit."
                )
            if response.status == 204 and not encoded:
                return {}
            payload = json.loads(encoded)
            if not isinstance(payload, dict):
                raise ValueError("Expected object")
            if not 200 <= response.status < 300:
                error = payload.get("error", {})
                code = error.get("code") if isinstance(error, dict) else None
                allowed = {
                    "EVALUATION_COMPARISON_SAME_RUN",
                    "EVALUATION_COMPARISON_NO_REPORT",
                    "EVALUATION_COMPARISON_UNAVAILABLE",
                    "EVALUATION_COMPARISON_INPUT_MISMATCH",
                    "EVALUATION_NOT_FOUND",
                    "EVALUATION_UNAVAILABLE",
                    "EVALUATION_CASES_INVALID",
                    "EVALUATION_DATASET_NOT_FOUND",
                    "EVALUATION_DATASET_CHANGED",
                    "EVALUATION_DATASET_LIMIT",
                    "EVALUATION_REPORT_TOO_LARGE",
                    "COMPARISON_SAME_RUN",
                    "COMPARISON_NOT_COMPLETED",
                    "COMPARISON_LIMIT",
                    "COMPARISON_UNAVAILABLE",
                    "COMPARISON_REPOSITORY_MISMATCH",
                    "HOOK_WORKSPACE_MISMATCH",
                    "HOOK_EXAMPLE_TOO_LARGE",
                    "LABEL_TARGET_INVALID",
                    "LABEL_RANGE_INVALID",
                    "LABEL_NOT_FOUND",
                    "PROVENANCE_LIMIT",
                    "INDEX_CHANGED",
                    "INDEX_JOB_NOT_FOUND",
                    "INDEX_FILE_NOT_FOUND",
                    "INDEX_BUSY",
                    "SOURCE_UNAVAILABLE",
                    "SOURCE_CHANGED",
                    "SOURCE_RANGE_INVALID",
                    "SOURCE_EXCERPT_TOO_LARGE",
                    "CONTEXT_TIMEOUT",
                    "UNAUTHENTICATED",
                    "ORIGIN_REJECTED",
                    "REQUEST_TOO_LARGE",
                    "SHUTDOWN_UNAVAILABLE",
                    "REPOSITORY_NOT_FOUND",
                    "REPOSITORY_ALREADY_REGISTERED",
                    "INVALID_ROOT",
                    "UNSAFE_ROOT",
                    "REPOSITORY_UNAVAILABLE",
                    "REPOSITORY_IDENTITY_CHANGED",
                    "SNAPSHOT_CHANGED",
                    "INVALID_SELECTION",
                    "INVALID_PATH",
                    "BUSY",
                    "VALIDATION_ERROR",
                    "LIMIT_EXCEEDED",
                    "RESPONSE_TOO_LARGE",
                    "DATABASE_ERROR",
                    "NOT_A_REPOSITORY",
                    "SELECT_REPOSITORY_ROOT",
                    "GIT_UNAVAILABLE",
                    "GIT_TIMEOUT",
                    "JOB_NOT_FOUND",
                    "JOB_NOT_RETRYABLE",
                    "IDEMPOTENCY_CONFLICT",
                    "QUEUE_FULL",
                    "JOB_LIMIT",
                    "SERVICE_STOPPING",
                }
                raise ServiceError(
                    code if code in allowed else "API_REQUEST_FAILED",
                    "The local service rejected the request. Check its API documentation for this error code.",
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
