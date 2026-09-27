#!/usr/bin/env bash
# Keep the Cinetra service available when Lightning replaces the Studio machine.
set -euo pipefail
cd "$(dirname "$0")/.."

STARTUP_FILE="$PWD/.lightning_studio/on_start.sh"
mkdir -p "$(dirname "$STARTUP_FILE")"
if [[ ! -e "$STARTUP_FILE" ]]; then
  printf '#!/usr/bin/env bash\n' > "$STARTUP_FILE"
fi
chmod u+x "$STARTUP_FILE"
if grep -Fq '# CINETRA_AUTOSTART_BEGIN' "$STARTUP_FILE"; then
  exit 0
fi

cat >> "$STARTUP_FILE" <<'EOF'

# CINETRA_AUTOSTART_BEGIN
# /etc is rebuilt when Lightning moves this Studio to another machine.
# Restore Cinetra's service from the persistent project after each start.
mkdir -p /teamspace/studios/this_studio/.lightning_studio/logs
if [[ ! -f /teamspace/studios/this_studio/revideo/node_modules/typescript/bin/tsc ]]; then
  bash /teamspace/studios/this_studio/scripts/setup-revideo.sh \
    >> /teamspace/studios/this_studio/.lightning_studio/logs/cinetra-service.log 2>&1 || \
    echo 'Cinetra Revideo setup failed; inspect the private startup log.' >&2
fi
if ! systemctl is-active --quiet cinetra.service; then
  bash /teamspace/studios/this_studio/scripts/install-lightning-service.sh \
    >> /teamspace/studios/this_studio/.lightning_studio/logs/cinetra-service.log 2>&1
fi
# CINETRA_AUTOSTART_END
EOF
