#!/usr/bin/env bash
# Only the bundled local Compose instance. Drop the random test database we create.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -n "${VFX_DATABASE_URL:-}" || ! -f .env.vfx ]]; then
  echo 'Use VFX_TEST_DATABASE_URL with bash scripts/check.sh test for external PostgreSQL.' >&2
  exit 2
fi
db=vfx_test_$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(8))')
pg() { docker compose --env-file .env.vfx exec -T db "$@"; }
pg createdb -U vfx "$db"
trap 'pg dropdb -U vfx "$db"' EXIT
export VFX_TEST_DATABASE_URL="postgresql://vfx:$(cut -d= -f2 .env.vfx)@127.0.0.1:55432/$db"
bash scripts/check.sh test
