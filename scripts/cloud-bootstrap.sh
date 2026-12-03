#!/bin/bash
# Per-session bootstrap for a Claude Code cloud session (see
# docs/deploy/claude-code-cloud.md). Run it once at the start of a session:
#
#     bash scripts/cloud-bootstrap.sh
#
# The environment's setup script installs the system packages; this starts the
# services (a restored VM snapshot has the files but no running daemons) and
# installs the API in editable mode so pytest/ruff/alembic work without Docker.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> services"
service postgresql start >/dev/null 2>&1 || true
service redis-server start >/dev/null 2>&1 || redis-server --daemonize yes
until pg_isready -q; do sleep 1; done
redis-cli ping >/dev/null

echo "==> python deps"
python3 -m pip install --break-system-packages --quiet -e "apps/api[dev]"

echo "==> migrations"
cd apps/api
export DATABASE_URL="postgresql+asyncpg://soakingarri:soakingarri_dev@localhost:5432/soakingarri"
export REDIS_URL="redis://localhost:6379/0"
export ENVIRONMENT=development
export JWT_SECRET_KEY="${JWT_SECRET_KEY:-cloud-session-dev-secret}"
alembic upgrade head

cat <<'NOTE'

Ready. In this session:
  cd apps/api
  python -m pytest tests -q          # REDIS_URL defaults to db 1 in conftest
  ruff check app tests
  aws sts get-caller-identity        # uses the environment's AWS_* variables
NOTE
