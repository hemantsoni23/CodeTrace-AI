import subprocess
import tempfile
from pathlib import Path


class SyntheticRepository:
    def __init__(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="codetrace test ")
        self.root = Path(self.temporary.name)
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def write(self, name, content):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def baseline(self, name="sample.py", source="value = 1\n"):
        self.write(name, source)
        self.git("add", "--", name)

    def close(self):
        self.temporary.cleanup()
