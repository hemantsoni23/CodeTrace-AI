import socket
import unittest
from unittest.mock import patch

from codetrace.errors import ReviewError
from codetrace.repository import Repository
from codetrace.service import EngineService
from support import SyntheticRepository


class EngineServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fixture = SyntheticRepository()
        self.addCleanup(self.fixture.close)
        self.fixture.baseline(source="value = 1\n")
        self.fixture.write("sample.py", "value = 2\n")
        self.service = EngineService(Repository(self.fixture.root))

    async def test_inspection_is_offline_and_separates_index_from_disk(self):
        with patch.object(socket, "create_connection", side_effect=AssertionError("Unexpected network")):
            staged = await self.service.dispatch("changes.list", {"scope": "staged"})
            unstaged = await self.service.dispatch("changes.list", {"scope": "unstaged"})
        self.assertEqual(staged["changes"][0]["after"], "value = 1\n")
        self.assertEqual(unstaged["changes"][0]["before"], "value = 1\n")
        self.assertEqual(unstaged["changes"][0]["after"], "value = 2\n")

    async def test_health_and_workspace_metadata(self):
        self.assertEqual((await self.service.dispatch("engine.health", {}))["protocol_version"], 1)
        workspace = await self.service.dispatch("workspace.inspect", {})
        self.assertEqual(workspace["name"], self.fixture.root.name)
        self.assertEqual(workspace["root"], str(self.fixture.root.resolve()))

    async def test_invalid_scope_and_selection_are_rejected(self):
        for params in [{}, {"scope": "both"}, {"scope": []}, {"scope": "unstaged", "paths": [True]},
                       {"scope": "staged", "paths": ["sample.py"]}, {"scope": "untracked"}]:
            with self.subTest(params=params), self.assertRaises(ReviewError):
                await self.service.dispatch("changes.list", params)

    async def test_future_review_methods_are_not_exposed(self):
        with self.assertRaises(ReviewError) as caught:
            await self.service.dispatch("review.start", {})
        self.assertEqual(caught.exception.code, "METHOD_NOT_FOUND")
