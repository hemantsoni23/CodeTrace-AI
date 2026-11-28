#!/bin/sh
set -eu
project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
node -e 'const [major, minor] = process.versions.node.split(".").map(Number); if (major < 22 || (major === 22 && minor < 12)) throw new Error("Node.js 22.12+ is required")'
npm --prefix "$project_root/dashboard" ci
npm --prefix "$project_root/dashboard" run api:check
npm --prefix "$project_root/dashboard" run build
