#!/usr/bin/env bash
# Run web, planning and rendering. Queues remain in SQLite on restart.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -n "${LIGHTNING_CLOUDSPACE_HOST:-}" ]]; then
  export CINETRA_HTTPS="${CINETRA_HTTPS:-1}"
fi
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py render_worker &
CINETRA_WORKER_PID=$!
.venv/bin/python manage.py planning_worker &
CINETRA_PLANNING_PID=$!
.venv/bin/gunicorn cinetra.site.wsgi:application --bind "0.0.0.0:${PORT:-8080}" --workers 1 --threads 4 --timeout 60 --access-logfile - &
CINETRA_WEB_PID=$!
trap 'kill "$CINETRA_WORKER_PID" "$CINETRA_PLANNING_PID" "$CINETRA_WEB_PID" 2>/dev/null || true' EXIT INT TERM
wait -n "$CINETRA_WORKER_PID" "$CINETRA_PLANNING_PID" "$CINETRA_WEB_PID"
