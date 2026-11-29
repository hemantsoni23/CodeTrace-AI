import argparse
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from codetrace_backend.errors import ServiceError
from codetrace_backend.review_cli import execute, wait_timeout


class ReviewCliTests(unittest.TestCase):
    def test_wait_timeout_does_not_cancel_the_job(self):
        client = Mock()
        client.request.return_value = {"status": "running"}
        args = SimpleNamespace(command="jobs", job_action="wait", job_id=uuid4(), timeout=1)
        with patch("codetrace_backend.review_cli.time.monotonic", side_effect=[0, 2]):
            with self.assertRaises(ServiceError) as caught:
                execute(client, args)
        self.assertEqual(caught.exception.code, "WAIT_TIMEOUT")
        self.assertEqual(client.request.call_count, 1)
        self.assertEqual(client.request.call_args.args[0], "GET")

    def test_wait_duration_bounds_reject_invalid_or_non_finite_values(self):
        for value in ("0", "-1", "301", "nan", "inf"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                wait_timeout(value)
        self.assertEqual(wait_timeout("0.5"), 0.5)
