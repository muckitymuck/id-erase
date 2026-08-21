#!/usr/bin/env bash
# Idempotent Cloud Agent install. Safe on Cursor's default Ubuntu image
# (which lacks python3-venv) and on the custom .cursor/Dockerfile image.
set -euo pipefail

cd "$(dirname "$0")/.."

venv_ok() {
  [ -x .venv/bin/python ] && .venv/bin/python -c "import pip" >/dev/null 2>&1
}

if ! venv_ok; then
  rm -rf .venv
  if ! python3 -m venv .venv >/tmp/id-erase-venv.log 2>&1; then
    echo "python3 -m venv failed; installing python3.12-venv and retrying"
    cat /tmp/id-erase-venv.log >&2 || true
    sudo apt-get update -qq
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
      python3.12-venv python3.12-dev build-essential libpq-dev
    rm -rf .venv
    python3 -m venv .venv
  fi
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e "./packages/erasure-executor[test,lint]"
.venv/bin/python -m pip install -e "./packages/erasure-cli[test]"
.venv/bin/python -m playwright install chromium
