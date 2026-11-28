#!/bin/sh
set -eu
project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"${PYTHON:-python3}" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ is required"'
if ! command -v uv >/dev/null 2>&1; then
    echo "Install uv first: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi
uv sync --project "$project_root/backend" --locked --python "${PYTHON:-python3}"
