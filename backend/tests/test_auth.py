import unittest
from pathlib import Path

from codetrace_backend.auth import AuthManager
from codetrace_backend.config import Settings
from codetrace_backend.errors import ServiceError


class AuthTests(unittest.TestCase):
    def test_session_expiry_releases_capacity_and_old_tokens_are_invalid(self):
        current = [100.0]
        auth = AuthManager(
            "a" * 43,
            Settings(Path("/tmp/test-state"), max_sessions=1, session_ttl=60),
            clock=lambda: current[0],
        )
        value, session = auth.issue_session()
        self.assertNotIn(value, auth.sessions)
        self.assertNotIn(session.csrf_token, repr(session))
        with self.assertRaises(ServiceError) as caught:
            auth.issue_session()
        self.assertEqual(caught.exception.code, "SESSION_LIMIT")
        current[0] = 161.0
        with self.assertRaises(ServiceError):
            auth.session(value)
        auth.issue_session()
        self.assertEqual(len(auth.sessions), 1)

    def test_bearer_and_csrf_checks_handle_unicode_and_wrong_tokens(self):
        auth = AuthManager("a" * 43, Settings(Path("/tmp/test-state")))
        self.assertTrue(auth.valid_token("a" * 43))
        self.assertFalse(auth.valid_token("different"))
        self.assertFalse(auth.valid_token("untrusted-☃"))
        _, session = auth.issue_session()
        self.assertFalse(auth.valid_csrf(session, None))
        self.assertFalse(auth.valid_csrf(session, "☃"))
        self.assertTrue(auth.valid_csrf(session, session.csrf_token))
