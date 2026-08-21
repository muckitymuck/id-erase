#!/usr/bin/env bash
# Per-boot Cloud Agent start. MUST exit 0: a non-zero status is reported in
# Slack as "The agent failed to start."
#
# Starts PostgreSQL when a cluster exists; otherwise skips. Recreates the
# /plans and /artifacts paths the executor config hard-codes from compose.
set -u

ROOT="/workspace"
if [ ! -d "$ROOT" ]; then
  ROOT="$(cd "$(dirname "$0")/.." && pwd)"
fi

sudo ln -sfn "$ROOT/workspace-template/plans" /plans || true
sudo mkdir -p /artifacts || true
sudo chown -R "$(id -u)":"$(id -g)" /artifacts || true

if ! command -v pg_ctlcluster >/dev/null 2>&1; then
  exit 0
fi

cluster_line="$(pg_lsclusters --no-header 2>/dev/null | awk '{print $1, $2}' | head -n1 || true)"
if [ -z "${cluster_line}" ]; then
  exit 0
fi

if ! pg_isready -q 2>/dev/null; then
  # shellcheck disable=SC2086
  sudo pg_ctlcluster ${cluster_line} start || true
fi

for _ in 1 2 3 4 5 6 7 8 9 10; do
  pg_isready -q 2>/dev/null && break
  sleep 1
done

if ! pg_isready -q 2>/dev/null; then
  echo "PostgreSQL did not become ready; continuing without DB" >&2
  exit 0
fi

if ! sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='erasure'" 2>/dev/null | grep -q 1; then
  sudo -u postgres psql -c "CREATE ROLE erasure LOGIN PASSWORD 'erasure'" || true
fi
if ! sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='erasure'" 2>/dev/null | grep -q 1; then
  sudo -u postgres createdb -O erasure erasure || true
fi

exit 0
