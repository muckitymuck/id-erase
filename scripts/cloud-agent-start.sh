#!/usr/bin/env bash
# Per-boot Cloud Agent start. Must exit 0 so Slack/web agents can boot.
# Starts PostgreSQL when the cluster exists; otherwise skips (unit tests
# still run). Recreates the /plans and /artifacts paths the executor config
# hard-codes from docker-compose.
set -euo pipefail

if [ ! -e /plans ]; then
  sudo ln -sfn /workspace/workspace-template/plans /plans
fi
sudo mkdir -p /artifacts
sudo chown -R "$(id -u)":"$(id -g)" /artifacts || true

if ! command -v pg_ctlcluster >/dev/null 2>&1; then
  exit 0
fi

cluster_line="$(pg_lsclusters --no-header 2>/dev/null | awk '{print $1, $2}' | head -n1 || true)"
if [ -z "${cluster_line}" ]; then
  exit 0
fi

# shellcheck disable=SC2086
if ! pg_isready -q; then
  sudo pg_ctlcluster ${cluster_line} start
fi

if ! pg_isready -q; then
  echo "PostgreSQL did not become ready" >&2
  exit 1
fi

if ! sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='erasure'" | grep -q 1; then
  sudo -u postgres psql -c "CREATE ROLE erasure LOGIN PASSWORD 'erasure'"
fi
if ! sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='erasure'" | grep -q 1; then
  sudo -u postgres createdb -O erasure erasure
fi
