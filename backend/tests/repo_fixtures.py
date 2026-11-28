import os
import subprocess
from pathlib import Path


def git(root: Path, *arguments: str) -> bytes:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(
        ["git", "-C", str(root), *arguments], env=environment, capture_output=True, check=True
    ).stdout


def make_repository(root: Path) -> Path:
    root.mkdir()
    git(root, "init", "-q")
    (root / "sample.py").write_text("value = 1\n")
    git(root, "add", "sample.py")
    (root / "sample.py").write_text("value = 2\n")
    return root
