#!/usr/bin/env bash
# Production start: apply DB migrations, then serve. Used by render.yaml.
set -euo pipefail
alembic upgrade head
exec gunicorn app.main:app -k uvicorn.workers.UvicornWorker \
  --workers "${WEB_CONCURRENCY:-1}" --bind "0.0.0.0:${PORT:-8000}" \
  --timeout 60 --graceful-timeout 20 --forwarded-allow-ips="*" \
  --access-logfile - --error-logfile -
