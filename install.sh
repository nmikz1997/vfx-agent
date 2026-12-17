#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
bash setup.sh "$@"
if [[ -z "${VFX_DATABASE_URL:-}" ]]; then
  if [[ ! -e .env.vfx ]]; then
    printf 'VFX_PASSWORD=%s\n' "$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(24))')" > .env.vfx
  fi
  docker compose --env-file .env.vfx up -d --wait db
fi
.venv/bin/python manage.py upgrade
.venv/bin/python manage.py doctor
echo "Ready. Register from this directory: codex mcp add vfx -- $PWD/.venv/bin/python $PWD/server.py"
