#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -c requirements.lock
mkdir -p input output models
if [ "${1:-}" = "--hands" ]; then
  .venv/bin/python -m pip install -c requirements.lock -r requirements-hands.txt -c requirements-hands.lock
  curl -fSL https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task -o models/hand.tmp
  echo 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1  models/hand.tmp' | sha256sum -c -
  .venv/bin/python model_registry.py enroll --id hand --source models/hand.tmp --sha256 fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
  rm models/hand.tmp
fi
ffmpeg -version >/dev/null
ffprobe -version >/dev/null
.venv/bin/python -m pip check
.venv/bin/python -c 'import server'
