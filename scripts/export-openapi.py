import json
import tempfile
from pathlib import Path

from codetrace_backend.app import create_app
from codetrace_backend.config import Settings

with tempfile.TemporaryDirectory(prefix="codetrace-schema-") as temporary:
    app = create_app(Settings(Path(temporary)), "schema-export-only")
    print(json.dumps(app.openapi()))
