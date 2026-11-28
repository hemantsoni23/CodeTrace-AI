import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from support import SyntheticRepository


class ProtocolTests(unittest.TestCase):
    def test_real_process_handshake_errors_duplicate_ids_and_shutdown(self):
        fixture = SyntheticRepository()
        self.addCleanup(fixture.close)
        requests = [
            "not json", "[]",
            json.dumps({"type": "request", "id": "one", "method": "engine.health"}),
            json.dumps({"type": "request", "id": "one", "method": "engine.health"}),
            json.dumps({"type": "request", "id": "two", "method": "invented"}),
            json.dumps({"type": "request", "id": "three", "method": "engine.shutdown"}),
        ]
        source = Path(__file__).resolve().parents[1] / "src"
        result = subprocess.run([sys.executable, "-m", "codetrace.main", "--workspace", str(fixture.root)], input="\n".join(requests) + "\n", text=True,
            capture_output=True, timeout=15, env={**os.environ, "PYTHONPATH": str(source)})
        self.assertEqual(result.returncode, 0, result.stderr)
        messages = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(messages[0]["type"], "ready")
        self.assertEqual(messages[0]["protocol_version"], 1)
        self.assertEqual(messages[1]["error"]["code"], "INVALID_REQUEST")
        self.assertEqual(messages[2]["error"]["code"], "INVALID_REQUEST")
        self.assertEqual(messages[3]["result"]["engine_version"], "0.1.0")
        self.assertEqual(messages[4]["error"]["code"], "DUPLICATE_ID")
        self.assertEqual(messages[5]["error"]["code"], "METHOD_NOT_FOUND")
        self.assertTrue(messages[6]["result"]["stopped"])
