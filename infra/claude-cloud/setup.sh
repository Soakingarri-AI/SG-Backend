#!/bin/bash
# Setup script for the "SG-Backend" Claude Code cloud environment.
#
# Paste or upload this in the environment dialog under "Setup script"
# (claude.ai/code -> environment selector -> settings icon).
#
# It runs as root on Ubuntu 24.04 before Claude Code starts, on the first
# session in the environment and again whenever this script, the allowed hosts
# or the ~7-day filesystem cache change. It must exit 0 and should finish in
# about five minutes, so it installs system packages only; per-session work
# (starting Postgres/Redis, installing the API in editable mode) lives in
# scripts/cloud-bootstrap.sh in this repo and is run by Claude each session.
#
# Environment variables set on the environment are NOT yet present here.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

echo "==> apt packages"
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    postgresql-16 \
    postgresql-server-dev-16 \
    redis-server \
    python3-venv \
    python3-pip \
    build-essential \
    git \
    unzip \
    curl \
    jq

echo "==> pgvector"
# Built from source: Ubuntu's postgresql-16-pgvector is 0.6.0, which has no
# halfvec type. Prod's pgvector/pgvector:pg16 image is newer, so match it here.
if git clone --depth 1 --branch v0.8.0 https://github.com/pgvector/pgvector.git /tmp/pgvector \
    && make -C /tmp/pgvector -s && make -C /tmp/pgvector -s install; then
    rm -rf /tmp/pgvector
else
    rm -rf /tmp/pgvector
    apt-get install -y -qq --no-install-recommends postgresql-16-pgvector
fi

echo "==> AWS CLI v2 (v1 has no s3vectors commands)"
if ! command -v aws >/dev/null 2>&1 || ! aws --version 2>&1 | grep -q 'aws-cli/2'; then
    curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o /tmp/awscliv2.zip
    unzip -q -o /tmp/awscliv2.zip -d /tmp
    /tmp/aws/install --update
    rm -rf /tmp/aws /tmp/awscliv2.zip
fi

echo "==> Postgres role + database (matches docker-compose defaults)"
service postgresql start
until pg_isready -q; do sleep 1; done
su - postgres -c "psql -tAc \"SELECT 1 FROM pg_roles WHERE rolname='soakingarri'\"" \
    | grep -q 1 || su - postgres -c \
    "psql -c \"CREATE ROLE soakingarri LOGIN PASSWORD 'soakingarri_dev' SUPERUSER\""
su - postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='soakingarri'\"" \
    | grep -q 1 || su - postgres -c "createdb -O soakingarri soakingarri"
su - postgres -c "psql -d soakingarri -c 'CREATE EXTENSION IF NOT EXISTS vector'"

# No pip baseline step on purpose: upgrading Debian's pip/setuptools/wheel
# fails with "Cannot uninstall wheel ... RECORD file not found", and nothing
# needs it — `pip install -e` builds in an isolated env with its own setuptools.

echo "==> setup complete"
