#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sudo apt-get update -qq
sudo apt-get install -y ffmpeg libcairo2-dev libpango1.0-dev pkg-config fonts-dejavu-core bubblewrap libnspr4 libnss3 libatk-bridge2.0-0 libgtk-3-0 libasound2t64 nscd
uv venv .venv --python 3.11
# Copy is required on Lightning: symlinked uv caches are not mounted in the renderer sandbox.
uv pip install --python .venv/bin/python --link-mode copy -r requirements.lock
uv pip install --python .venv/bin/python --no-deps -e .
(cd revideo && DISABLE_TELEMETRY=true npm ci --no-audit --no-fund)
.venv/bin/cinetra doctor
