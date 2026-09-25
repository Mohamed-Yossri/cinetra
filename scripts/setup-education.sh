#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv pip install --python .venv/bin/python --link-mode copy -e .
mkdir -p data/models/kokoro
if [[ ! -s data/models/kokoro/kokoro-v1.0.onnx ]]; then
  curl -fL --retry 3 -o data/models/kokoro/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx
fi
if [[ ! -s data/models/kokoro/voices-v1.0.bin ]]; then
  curl -fL --retry 3 -o data/models/kokoro/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin
fi
.venv/bin/python - <<'PY'
from pathlib import Path
from kokoro_onnx import Kokoro
root = Path('data/models/kokoro')
model = Kokoro(str(root / 'kokoro-v1.0.onnx'), str(root / 'voices-v1.0.bin'))
assert 'af_heart' in model.get_voices()
print('Kokoro is ready.')
PY
