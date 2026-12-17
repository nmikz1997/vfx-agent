#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -x .venv/bin/python ]]; then
  export PATH="$PWD/.venv/bin:$PATH"
fi
case "${1:-all}" in
  lint|test|all) ;;
  *) echo 'Usage: bash scripts/check.sh [lint|test|all]' >&2; exit 2 ;;
esac
if [[ ${1:-all} != test ]]; then
  ruff check .
  ruff format --check .
  python scripts/guard.py
  python scripts/roadmap.py
  for script in setup.sh install.sh scripts/*.sh; do bash -n "$script"; done
fi
if [[ ${1:-all} != lint ]]; then
  if [[ -z "${VFX_TEST_DATABASE_URL:-}" || "${VFX_TEST_DATABASE_URL:-}" == "${VFX_DATABASE_URL:-}" ]]; then echo "Set a separate test database" >&2; exit 2; fi
  unset VFX_DATABASE_URL PYTHONOPTIMIZE
  python -m unittest discover -p 'test_*.py'
  VFX_DATABASE_URL="$VFX_TEST_DATABASE_URL" python manage.py upgrade
  python test_smoke.py
fi
