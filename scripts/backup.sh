#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
if [[ -n "${VFX_DATABASE_URL:-}" || ! -f .env.vfx ]]; then
  echo 'Only for the bundled Compose database. Use pg_dump for external DBs.' >&2
  exit 2
fi
mkdir -p data/backups
temp=$(mktemp data/backups/vfx-XXXXXXXX)
trap 'rm -f "$temp"' EXIT
pg() { docker compose --env-file .env.vfx exec -T db "$@"; }
pg pg_dump -U vfx -Fc vfx > "$temp"
pg pg_restore -l < "$temp" >/dev/null
dest="$temp-$(date -u +%Y%m%dT%H%M%SZ).dump"
mv "$temp" "$dest"
echo "$dest"
