import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "fixture-code:1"
OUTPUT = {
    "findings": [
        {
            "path": "sample.py",
            "line_start": 3,
            "line_end": 4,
            "category": "correctness",
            "severity": "warning",
            "title": "Potential hidden failure",
            "description": "The supplied handler may suppress unexpected errors.",
            "suggested_action": "Test the intended exception path.",
        }
    ]
}


def snapshot():
    return {
        "scope": "unstaged",
        "snapshot_hash": "a" * 64,
        "limitations": [],
        "files": [
            {
                "path": "sample.py",
                "skip_reason": None,
                "before": "value = 1\n",
                "after": "try:\n    work()\nexcept:\n    pass\n",
                "added_lines": [1, 2, 3, 4],
                "hunks": [{"old_start": 1, "old_count": 1, "new_start": 1, "new_count": 4}],
            }
        ],
    }


class ModelServer:
    def __init__(self):
        self.requests = []
        self.answers = [json.dumps(OUTPUT)]
        self.delay = 0
        self.chat_started = threading.Event()
        self.status = 200
        self.encoding = None
        self.cloud = False
        self.model = MODEL
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.respond()

            def do_POST(self):
                self.respond()

            def respond(self):
                body = json.loads(
                    self.rfile.read(int(self.headers.get("Content-Length", "0"))) or "{}"
                )
                owner.requests.append((self.command, self.path, body, dict(self.headers)))
                if self.path == "/api/version":
                    value = {"version": "fixture-ollama"}
                elif self.path == "/api/tags":
                    value = {
                        "models": [
                            {
                                "name": owner.model,
                                "digest": "b" * 64,
                                "size": 1024,
                                "details": {"format": "gguf"},
                                **(
                                    {"remote_host": "https://invalid.example"}
                                    if owner.cloud
                                    else {}
                                ),
                            }
                        ]
                    }
                elif self.path == "/api/show":
                    value = {"details": {"format": "gguf"}}
                else:
                    owner.chat_started.set()
                    time.sleep(owner.delay)
                    answer = owner.answers.pop(0) if len(owner.answers) > 1 else owner.answers[0]
                    value = {
                        "model": MODEL,
                        "done": True,
                        "done_reason": "stop",
                        "message": {"role": "assistant", "content": answer},
                        "prompt_eval_count": 123,
                        "eval_count": 42,
                    }
                encoded = json.dumps(value).encode()
                self.send_response(owner.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.send_header("Location", "http://127.0.0.1:1/should-not-follow")
                if owner.encoding:
                    self.send_header("Content-Encoding", owner.encoding)
                self.end_headers()
                try:
                    self.wfile.write(encoded)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        self.thread.start()
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
