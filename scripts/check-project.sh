#!/bin/sh
set -eu
project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$project_root"
if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != "--browser" ]; }; then
    echo "Usage: sh scripts/check-project.sh [--browser]" >&2
    exit 2
fi
backend/.venv/bin/ruff check backend engine scripts/export-openapi.py scripts/create-demo.py scripts/verify-release.py dashboard/test/server.py
backend/.venv/bin/ruff format --check backend scripts/export-openapi.py scripts/create-demo.py scripts/verify-release.py dashboard/test/server.py engine/tests/test_history.py
backend/.venv/bin/python -m unittest discover -s backend/tests
backend/.venv/bin/python -m unittest discover -s engine/tests
npm --prefix dashboard run api:check
npm --prefix dashboard test
npm --prefix dashboard run build
npm --prefix extension test
npm --prefix extension run test:integration
if [ "${1:-}" = "--browser" ]; then
    npm --prefix dashboard run test:e2e
fi
