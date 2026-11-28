import asyncio
import threading
import unittest
from unittest.mock import Mock

from codetrace_backend.repositories import RepositoryService


class InspectionConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_client_does_not_release_reader_slot_until_worker_finishes(self):
        started, finish = threading.Event(), threading.Event()
        service = RepositoryService(Mock())

        def read(*args):
            started.set()
            if not finish.wait(timeout=3):
                raise RuntimeError("Test worker was not released")
            return {"ok": True}

        service.snapshot_sync = read
        request = asyncio.create_task(service.snapshot("repo", "unstaged", [], None))
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 2))
            request.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await request
            self.assertTrue(service._inspection.locked())
        finally:
            finish.set()
        await asyncio.wait_for(service._inspection.acquire(), timeout=2)
        service._inspection.release()
