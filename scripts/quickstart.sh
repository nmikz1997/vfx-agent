#!/usr/bin/env bash
# One command after installing OS dependencies in WSL.
set -euo pipefail
cd "$(dirname "$0")/.."
for name in python3 docker ffmpeg ffprobe curl; do
  command -v "$name" >/dev/null || { echo "Missing $name. See README.md" >&2; exit 1; }
done
docker compose version >/dev/null
docker info >/dev/null
python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] in {(3,11),(3,12)} else "Use Python 3.11 or 3.12")'
if [[ -n "${VFX_DATABASE_URL:-}" ]]; then
  echo "For external PostgreSQL use install.sh and a separate test DB." >&2
  exit 2
fi
bash install.sh "${1:---hands}"
bash scripts/selftest.sh
.venv/bin/python scripts/demo.py
.venv/bin/python scripts/benchmark.py
if command -v codex >/dev/null; then
  if codex mcp get vfx >/dev/null 2>&1; then
    echo "Existing vfx configuration preserved. Check its path with codex mcp get vfx."
  else
    codex mcp add vfx -- "$PWD/.venv/bin/python" "$PWD/server.py"
  fi
else
  echo "Install Codex CLI and register vfx as described in README.md."
fi
