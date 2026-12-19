#!/bin/sh
set -eu
umask 077
project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$project_root"
if [ "$#" -gt 1 ]; then
    echo "Usage: sh scripts/build-release.sh [NEW_DIRECTORY]" >&2
    exit 2
fi
version=$(backend/.venv/bin/python -c 'from codetrace_backend import __version__; print(__version__)')
node -e 'const fs=require("node:fs"); for(const file of ["dashboard/package.json","extension/package.json"]) if(JSON.parse(fs.readFileSync(file)).version!==process.argv[1]) throw new Error("Release versions differ");' "$version"
destination=${1:-"$project_root/artifacts/codetrace-$version"}
if [ -e "$destination" ] || [ -L "$destination" ]; then
    echo "Choose a new release directory; existing files are never overwritten." >&2
    exit 1
fi
mkdir -p -- "$(dirname -- "$destination")"
mkdir -- "$destination"
destination=$(CDPATH= cd -- "$destination" && pwd)
printf 'Building CodeTrace %s into %s\n' "$version" "$destination"
npm --prefix dashboard run api:check
npm --prefix dashboard run build
uv build --project engine --out-dir "$destination"
uv build --project backend --out-dir "$destination"
npm --prefix extension run package -- --out "$destination/codetrace-local-review-$version.vsix"
uv export --project backend --locked --no-dev --no-header --no-hashes --no-emit-project --no-emit-package codetrace-engine --output-file "$destination/runtime-constraints.txt" >/dev/null
cp LICENSE "$destination/LICENSE"
cp docs/THIRD_PARTY_NOTICES.md "$destination/THIRD_PARTY_NOTICES.md"
cp docs/install-bundle.md "$destination/INSTALL.md"
backend/.venv/bin/python - "$destination" "$version" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

root, version = Path(sys.argv[1]), sys.argv[2]
files = sorted(path for path in root.iterdir() if path.is_file())
manifest = {
    "version": version, "api_version": 1, "schema_version": 9,
    "artifacts": [{"name": path.name, "bytes": path.stat().st_size,
                   "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in files],
}
(root / "release.json").write_text(json.dumps(manifest, indent=2) + "\n")
files.append(root / "release.json")
(root / "SHA256SUMS").write_text("".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in sorted(files)))
print(f"Built {len(manifest['artifacts'])} files; review INSTALL.md and SHA256SUMS. Nothing was published.")
PY
backend/.venv/bin/python scripts/verify-release.py "$destination"
