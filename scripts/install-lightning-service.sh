#!/usr/bin/env bash
# One-time setup on this Lightning Studio. Run from the project root.
set -euo pipefail
cd "$(dirname "$0")/.."
sudo install -d -m 0755 /usr/local/libexec
sudo install -m 0755 scripts/lightning-service-launcher.py /usr/local/libexec/cinetra-studio-launcher
sudo install -m 0644 scripts/cinetra.service /etc/systemd/system/cinetra.service
sudo systemctl daemon-reload
sudo systemctl enable --now cinetra.service
bash scripts/enable-lightning-autostart.sh
sudo systemctl --no-pager --full status cinetra.service
