#!/usr/bin/env bash
# Install the pinned renderer runtime on Lightning, never on the editing laptop.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -s)" != Linux || "$(uname -m)" != x86_64 ]]; then
  echo 'This renderer setup targets the Lightning Linux x86_64 machine.' >&2
  exit 1
fi
python3 - <<'PY'
import hashlib
from pathlib import Path
import subprocess
import urllib.request

version = 'v22.23.3'
filename = f'node-{version}-linux-x64.tar.xz'
base = f'https://nodejs.org/dist/{version}/'
tools = Path('data/tools').resolve()
tools.mkdir(parents=True, exist_ok=True)
installation = tools / filename.removesuffix('.tar.xz')
if not (installation / 'bin/node').is_file():
    with urllib.request.urlopen(base + 'SHASUMS256.txt', timeout=30) as response:
        entries = dict(line.split(maxsplit=1)[::-1] for line in response.read(200000).decode().splitlines())
    expected = entries.get(filename)
    if not expected or len(expected) != 64:
        raise RuntimeError('Official Node checksum is missing')
    archive = tools / filename
    with urllib.request.urlopen(base + filename, timeout=120) as source, archive.open('wb') as output:
        size = 0
        while block := source.read(1024 * 1024):
            size += len(block)
            if size > 100 * 1024 * 1024:
                raise RuntimeError('Node archive exceeded size limit')
            output.write(block)
    with archive.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
            raise RuntimeError('Official Node checksum did not match')
    subprocess.run(['tar', '-xJf', str(archive), '-C', str(tools)],
                   check=True, stdin=subprocess.DEVNULL)
    archive.unlink()
link = tools / 'node'
if link.is_symlink() and link.resolve() != installation:
    link.unlink()
if not link.exists():
    link.symlink_to(installation, target_is_directory=True)
if link.resolve() != installation:
    raise RuntimeError('data/tools/node already contains a different runtime')
print(f'Revideo runtime: Node {version}')
PY
export PATH="$PWD/data/tools/node/bin:$PATH"
export DISABLE_TELEMETRY=true
cd revideo
npm ci --no-audit --no-fund
node node_modules/typescript/bin/tsc --noEmit
