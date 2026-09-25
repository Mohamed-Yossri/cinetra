#!/usr/bin/env bash
# Run only on the Lightning GPU host. This never modifies the application venv.
set -euo pipefail
project_root="$(cd "$(dirname "$0")/.." && pwd)"
illustration_home="${CINETRA_ILLUSTRATION_HOME:-${CINETRA_DATA_DIR:-$project_root/data}}"
if [ "$(uname -s)" != "Linux" ] || ! command -v nvidia-smi >/dev/null; then
  echo 'Illustration setup requires the Linux GPU host.' >&2
  exit 1
fi
mkdir -p "$illustration_home/models"
bootstrap_python="${CINETRA_ILLUSTRATION_BOOTSTRAP_PYTHON:-$project_root/.venv/bin/python}"
if [ ! -x "$bootstrap_python" ]; then
  bootstrap_python=python3
fi
"$bootstrap_python" -m venv "$illustration_home/illustration-env"
illustration_python="$illustration_home/illustration-env/bin/python"
"$illustration_python" -m pip install --disable-pip-version-check 'pip==25.3'
"$illustration_python" -m pip install --disable-pip-version-check 'torch==2.8.0' --index-url https://download.pytorch.org/whl/cu128
"$illustration_python" -m pip install --disable-pip-version-check 'diffusers==0.36.0' 'transformers==4.57.6' 'accelerate==1.12.0' 'safetensors==0.7.0' 'huggingface-hub==0.36.0' 'Pillow==12.1.0' 'sentencepiece==0.2.1'
HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 "$illustration_python" - "$illustration_home" <<'PY'
import importlib.metadata
import json
import sys
from pathlib import Path
from huggingface_hub import snapshot_download
from diffusers import ZImagePipeline

revision = 'f332072aa78be7aecdf3ee76d5c247082da564a6'
root = Path(sys.argv[1]).resolve()
model = root / 'models' / 'z-image-turbo'
snapshot_download(
    'Tongyi-MAI/Z-Image-Turbo', revision=revision, local_dir=model,
    allow_patterns=['model_index.json', 'scheduler/*.json', 'text_encoder/*.json',
                    'text_encoder/*.safetensors', 'tokenizer/*.json', 'tokenizer/*.txt', 'transformer/*.json',
                    'transformer/*.safetensors', 'vae/*.json', 'vae/*.safetensors', 'README.md'],
    token=False, max_workers=3,
)
versions = {name: importlib.metadata.version(name) for name in
            ['torch', 'diffusers', 'transformers', 'accelerate', 'safetensors', 'huggingface-hub', 'Pillow']}
(model / 'cinetra-model.json').write_text(json.dumps({
    'model': 'Tongyi-MAI/Z-Image-Turbo', 'revision': revision,
    'license': 'Apache-2.0', 'packages': versions,
}, indent=2))
print(json.dumps({'status': 'installed', 'model': 'Tongyi-MAI/Z-Image-Turbo', 'revision': revision, 'packages': versions}))
PY
