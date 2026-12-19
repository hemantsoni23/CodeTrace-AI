import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from codetrace_backend.app import create_app
from codetrace_backend.auth import COOKIE_NAME
from codetrace_backend.config import Settings

TOKEN = "a" * 43


class ApiTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        self.settings = Settings(Path(temporary))
        self.stops = []
        self.app = create_app(self.settings, TOKEN, shutdown=lambda: self.stops.append(True))
        self.client = self.enterContext(TestClient(self.app, base_url=self.settings.origin))
        self.origin = {"Origin": self.settings.origin}
        self.bearer = {"Authorization": f"Bearer {TOKEN}"}

    def sign_in(self):
        response = self.client.post("/api/v1/session", json={"token": TOKEN}, headers=self.origin)
        self.assertEqual(response.status_code, 201, response.text)
        return response

    def test_public_health_is_minimal_and_authentication_is_required_for_details(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(
            response.json(), {"service": "codetrace", "status": "ready", "api_version": 1}
        )
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(self.client.get("/api/v1/status").status_code, 401)
        status = self.client.get("/api/v1/status", headers=self.bearer)
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json()["database"], "ready")
        self.assertEqual(status.json()["schema_version"], 9)
        self.assertEqual(status.json()["registered_repositories"], 0)
        self.assertEqual(
            status.json()["capabilities"],
            [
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
        )
        self.assertNotIn(str(self.settings.data_dir), status.text)

    def test_wrong_token_is_rejected_without_echoing_credentials(self):
        response = self.client.get(
            "/api/v1/status", headers={"Authorization": "Bearer never-log-this-secret"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("never-log-this-secret", response.text)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_cookie_is_opaque_http_only_and_strict_and_login_returns_only_csrf(self):
        response = self.sign_in()
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=strict", cookie)
        self.assertIn("Path=/api/v1", cookie)
        self.assertNotEqual(self.client.cookies.get(COOKIE_NAME), TOKEN)
        self.assertNotIn(TOKEN, response.text)
        self.assertNotIn(TOKEN, cookie)

    def test_cookie_reads_without_origin_require_csrf_proof(self):
        csrf = self.sign_in().json()["csrf_token"]
        self.assertEqual(self.client.get("/api/v1/status").status_code, 403)
        self.assertEqual(
            self.client.get("/api/v1/status", headers={"X-CSRF-Token": csrf}).status_code, 200
        )
        self.assertEqual(self.client.get("/api/v1/status", headers=self.origin).status_code, 200)

    def test_browser_writes_require_origin_and_csrf_even_with_a_valid_cookie(self):
        csrf = self.sign_in().json()["csrf_token"]
        no_csrf = self.client.post("/api/v1/service/stop", headers=self.origin)
        self.assertEqual(no_csrf.status_code, 403)
        self.assertEqual(no_csrf.json()["error"]["code"], "CSRF_REJECTED")
        self.assertEqual(
            self.client.post("/api/v1/service/stop", headers={"X-CSRF-Token": csrf}).status_code,
            403,
        )
        self.assertEqual(self.stops, [])
        stopped = self.client.post(
            "/api/v1/service/stop", headers={**self.origin, "X-CSRF-Token": csrf}
        )
        self.assertEqual(stopped.json(), {"status": "stopping"})
        self.assertEqual(self.stops, [True])

    def test_non_browser_token_client_can_request_shutdown_without_origin(self):
        response = self.client.post("/api/v1/service/stop", headers=self.bearer)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stops, [True])

    def test_session_inspection_restores_csrf_without_renewing_or_mutating_session(self):
        created = self.sign_in().json()
        cookie = self.client.cookies.get(COOKIE_NAME)
        response = self.client.post("/api/v1/session/inspect", headers=self.origin)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["csrf_token"], created["csrf_token"])
        self.assertLessEqual(response.json()["expires_in"], created["expires_in"])
        self.assertEqual(self.client.cookies.get(COOKIE_NAME), cookie)
        self.assertEqual(self.client.post("/api/v1/session/inspect").status_code, 403)

    def test_session_rotation_revokes_old_cookie_and_logout_revokes_current_cookie(self):
        self.sign_in()
        old = self.client.cookies.get(COOKIE_NAME)
        csrf = self.sign_in().json()["csrf_token"]
        self.assertEqual(
            self.client.get(
                "/api/v1/status", headers={**self.origin, "Cookie": f"{COOKIE_NAME}={old}"}
            ).status_code,
            401,
        )
        current = self.client.cookies.get(COOKIE_NAME)
        response = self.client.delete(
            "/api/v1/session", headers={**self.origin, "X-CSRF-Token": csrf}
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(
            self.client.get(
                "/api/v1/status", headers={**self.origin, "Cookie": f"{COOKIE_NAME}={current}"}
            ).status_code,
            401,
        )

    def test_foreign_null_and_missing_login_origins_are_rejected(self):
        for origin in (
            "https://evil.example",
            "null",
            "http://localhost:8765",
            "http://127.0.0.1:9999",
        ):
            with self.subTest(origin=origin):
                response = self.client.post(
                    "/api/v1/session", json={"token": TOKEN}, headers={"Origin": origin}
                )
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("access-control-allow-origin", response.headers)
        self.assertEqual(
            self.client.post("/api/v1/session", json={"token": TOKEN}).status_code, 403
        )

    def test_foreign_origin_is_rejected_even_with_valid_bearer(self):
        self.assertEqual(
            self.client.get(
                "/api/v1/status", headers={**self.bearer, "Origin": "http://evil.example"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/v1/health", headers={"Sec-Fetch-Site": "same-site"}).status_code,
            403,
        )

    def test_host_and_duplicate_security_headers_are_rejected(self):
        self.assertEqual(
            self.client.get("/api/v1/health", headers={"Host": "evil.example"}).status_code, 400
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/health",
                headers=[("Origin", self.settings.origin), ("Origin", self.settings.origin)],
            ).status_code,
            400,
        )

    def test_validation_errors_do_not_contain_submitted_values(self):
        secret = "private-body-value"
        response = self.client.post(
            "/api/v1/session", json={"token": secret, "extra": secret}, headers=self.origin
        )
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(secret, response.text)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")

    def test_body_limits_apply_to_declared_and_chunked_content(self):
        oversized = b"x" * (self.settings.max_body_bytes + 1)
        for content in (oversized, iter([oversized[:100], oversized[100:]])):
            response = self.client.post("/api/v1/session", content=content, headers=self.origin)
            self.assertEqual(response.status_code, 413)

    def test_error_envelope_and_headers_share_a_server_generated_request_id(self):
        response = self.client.get("/api/v1/missing", headers={"X-Request-ID": "untrusted-id"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["request_id"], response.headers["x-request-id"])
        self.assertNotEqual(response.headers["x-request-id"], "untrusted-id")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")

    def test_url_credentials_and_cors_preflight_are_not_accepted(self):
        response = self.client.get("/api/v1/health?token=never-log-this")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("never-log-this", response.text)
        response = self.client.options(
            "/api/v1/session",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("access-control-allow-origin", response.headers)

    def test_openapi_contract_is_authenticated_and_describes_auth_and_safe_errors(self):
        self.assertEqual(self.client.get("/api/v1/schema").status_code, 401)
        response = self.client.get("/api/v1/schema", headers=self.bearer)
        self.assertEqual(response.status_code, 200)
        schema = response.json()
        self.assertIn("LocalToken", schema["components"]["securitySchemes"])
        self.assertIn("ErrorResponse", schema["components"]["schemas"])
        self.assertIn("security", schema["paths"]["/api/v1/status"]["get"])
        self.assertEqual(self.client.get("/docs").status_code, 404)

    def test_unexpected_failures_are_redacted_in_response_and_logs(self):
        @self.app.get("/api/v1/test-failure")
        async def fail():
            raise RuntimeError(TOKEN)

        with self.assertLogs("codetrace_backend.boundary", level="ERROR") as logs:
            response = self.client.get("/api/v1/test-failure")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "INTERNAL_ERROR")
        self.assertNotIn(TOKEN, response.text + " ".join(logs.output))
