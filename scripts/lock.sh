#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
opts=(--universal --python-version 3.11 --no-header --no-annotate)
uv pip compile "${opts[@]}" requirements.txt -o requirements.lock
for group in dev gpu hands; do
  uv pip compile "${opts[@]}" -c requirements.lock "requirements-$group.txt" -o "requirements-$group.lock"
done
