import argparse
import hashlib
import json
import tarfile
import zipfile
from pathlib import Path


def verify(root: Path) -> None:
    manifest = json.loads((root / "release.json").read_text())
    version = manifest["version"]
    assert manifest["api_version"] == 1 and manifest["schema_version"] == 9
    rows = manifest["artifacts"]
    names = {row["name"] for row in rows}
    assert len(names) == len(rows), "Duplicate artifact names"
    assert {path.name for path in root.iterdir()} == names | {
        "release.json",
        "SHA256SUMS",
    }
    for row in rows:
        path = root / row["name"]
        assert path.name == row["name"] and path.is_file() and not path.is_symlink()
        assert path.stat().st_size == row["bytes"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], path.name
    checksums = {}
    for line in (root / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert name not in checksums and name == Path(name).name
        checksums[name] = digest
    assert set(checksums) == names | {"release.json"}
    for name, digest in checksums.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name

    license_text = (root / "LICENSE").read_bytes()
    for wheel in root.glob("*.whl"):
        with zipfile.ZipFile(wheel) as archive:
            members = archive.namelist()
            assert any(
                archive.read(name) == license_text
                for name in members
                if name.endswith("/LICENSE")
            ), wheel.name
            assert not any(
                part in name
                for name in members
                for part in ("access.token", ".sqlite3", ".local-runtime/", "/tests/")
            )
            if wheel.name.startswith("codetrace_backend-"):
                notice = archive.read(
                    "codetrace_backend/dashboard_dist/assets/third-party-licenses.txt"
                ).decode()
                assert all(
                    name in notice
                    for name in (
                        "react ",
                        "react-dom ",
                        "scheduler ",
                        "Permission is hereby",
                    )
                )
                assert "codetrace_backend/dashboard_dist/index.html" in members
    assert len(list(root.glob("*.whl"))) == len(list(root.glob("*.tar.gz"))) == 2
    for source in root.glob("*.tar.gz"):
        with tarfile.open(source) as archive:
            assert any(
                archive.extractfile(member).read() == license_text
                for member in archive.getmembers()
                if member.isfile() and member.name.endswith("/LICENSE")
            ), source.name
    with zipfile.ZipFile(root / f"codetrace-local-review-{version}.vsix") as archive:
        assert json.loads(archive.read("extension/package.json"))["version"] == version
        assert archive.read("extension/LICENSE.txt") == license_text
        assert all(
            name in {"extension.vsixmanifest", "[Content_Types].xml"}
            or name.startswith(("extension/out/src/", "extension/media/"))
            or name
            in {
                "extension/package.json",
                "extension/readme.md",
                "extension/LICENSE.txt",
            }
            for name in archive.namelist()
        ), "Unexpected files in client-only VSIX"
    print(
        f"CodeTrace {version}: checksums, Python licenses/assets and client-only VSIX verified."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Verify a locally built CodeTrace release bundle"
    )
    parser.add_argument("directory", type=Path)
    arguments = parser.parse_args()
    verify(arguments.directory.resolve())
