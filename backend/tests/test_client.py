import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from codetrace_backend.client import LocalClient
from codetrace_backend.config import Settings
from codetrace_backend.errors import ServiceError


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.client = LocalClient(Settings(Path("/tmp/test-state")), "a" * 43)

    def connection(self, payload, status=200):
        connection = Mock()
        connection.getresponse.return_value.status = status
        connection.getresponse.return_value.read.return_value = json.dumps(payload).encode()
        return connection

    def test_wrong_service_and_api_versions_fail_the_health_handshake(self):
        for payload, code in [
            ({"service": "other", "status": "ready", "api_version": 1}, "WRONG_SERVICE"),
            (
                {"service": "codetrace", "status": "ready", "api_version": 2},
                "API_VERSION_UNSUPPORTED",
            ),
            (
                {"service": "codetrace", "status": "ready", "api_version": True},
                "API_VERSION_UNSUPPORTED",
            ),
        ]:
            with patch(
                "codetrace_backend.client.http.client.HTTPConnection",
                return_value=self.connection(payload),
            ):
                with self.assertRaises(ServiceError) as caught:
                    self.client.health()
            self.assertEqual(caught.exception.code, code)

    def test_redirects_are_not_followed_and_remote_error_details_are_not_echoed(self):
        connection = self.connection(
            {"error": {"code": "arbitrary-private-value", "message": "private-value"}}, 302
        )
        with patch(
            "codetrace_backend.client.http.client.HTTPConnection", return_value=connection
        ) as factory:
            with self.assertRaises(ServiceError) as caught:
                self.client.request("GET", "/api/v1/status")
        self.assertEqual(factory.call_count, 1)
        self.assertNotIn("private-value", str(caught.exception))
        connection.close.assert_called_once()

    def test_malformed_and_oversized_responses_are_rejected(self):
        for body in (b"not JSON", b"[]", b"x" * (1024 * 1024 + 1)):
            connection = self.connection({})
            connection.getresponse.return_value.read.return_value = body
            with patch(
                "codetrace_backend.client.http.client.HTTPConnection", return_value=connection
            ):
                with self.assertRaises(ServiceError) as caught:
                    self.client.request("GET", "/api/v1/status")
            self.assertEqual(caught.exception.code, "INVALID_API_RESPONSE")

    def test_local_requests_use_a_fixed_loopback_host_and_credentials_only_in_header(self):
        connection = self.connection({"ok": True})
        with patch(
            "codetrace_backend.client.http.client.HTTPConnection", return_value=connection
        ) as factory:
            self.client.request("GET", "/api/v1/status")
        factory.assert_called_once_with("127.0.0.1", 8765, timeout=2)
        args, kwargs = connection.request.call_args
        self.assertEqual(args, ("GET", "/api/v1/status"))
        self.assertEqual(kwargs["headers"], {"Authorization": "Bearer " + "a" * 43})
