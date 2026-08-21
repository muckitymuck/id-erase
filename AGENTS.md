# AGENTS.md

## Cursor Cloud specific instructions

This repo is the **id-erase** personal-data-removal agent: a Python monorepo with two packages
under `packages/` — `erasure-executor` (FastAPI service + run engine) and `erasure-cli`
(the `id-erase` operator CLI). The canonical run/test commands live in the root `Makefile`
and each package's `pyproject.toml`; docs are in `prelim-*.md` and `.claude/*.md`.

### Environment model

Cloud Agents (including Slack `@Cursor` runs) use `.cursor/environment.json` when that file
exists on the checked-out revision. That config builds `.cursor/Dockerfile` (Ubuntu 24.04 with
Python 3.12, `python3.12-venv`, and PostgreSQL), then runs:

- `install`: `./scripts/cloud-agent-install.sh` — creates `.venv` and installs both packages.
  On Cursor's **default** image (no Dockerfile yet) `python3 -m venv` fails because `ensurepip`
  / `python3.12-venv` is missing; the script installs that package and retries. A previous
  pip-only update script without this fallback is what made Slack agents report **failed to start**.
- `start`: `./scripts/cloud-agent-start.sh` — idempotent. Starts Postgres when a cluster
  exists, creates role/db `erasure`, and recreates `/plans` + `/artifacts`. If Postgres is not
  installed, it exits 0 so the agent can still boot (unit tests do not need the database).
- `terminals`: `erasure-executor` uvicorn on `:8080`.

Do not put `python3 -m venv .venv` in install without the apt fallback: Slack/web agents that
boot from the default Ubuntu image will fail during setup.

After `install` has run, `source /workspace/.venv/bin/activate`. The Dockerfile already
contains `postgresql`, `python3.12-venv`, `build-essential`, and `libpq-dev`.

### Starting services (start script does this on boot; rerun only if you killed them)

1. **PostgreSQL** (role/db/password all `erasure`, already created and persisted):
   ```bash
   sudo pg_ctlcluster 16 main start
   ```
2. **Runtime paths for the committed config.** `config/executor.config.yaml` hard-codes the
   Docker mount paths `/plans` and `/artifacts`, so recreate them if missing (they normally
   persist in the snapshot):
   ```bash
   sudo ln -sfn /workspace/workspace-template/plans /plans
   sudo mkdir -p /artifacts && sudo chown -R "$USER":"$USER" /artifacts
   ```
3. **Executor** (FastAPI on `:8080`). Env values mirror `docker-compose.yml`:
   ```bash
   source /workspace/.venv/bin/activate
   export ERASURE_EXECUTOR_CONFIG=/workspace/config/executor.config.yaml \
     ERASURE_EXECUTOR_AUTO_CREATE_SCHEMA=true \
     DATABASE_URL="postgresql+psycopg://erasure:erasure@localhost:5432/erasure" \
     EXECUTOR_TOKEN="dev-token-change-me" \
     PII_ENCRYPTION_KEY="0000000000000000000000000000000000000000000000000000000000000000" \
     AGENT_EMAIL_ADDRESS="agent@localhost" AGENT_EMAIL_IMAP_HOST="localhost" \
     AGENT_EMAIL_SMTP_HOST="localhost" AGENT_EMAIL_SMTP_PORT="1025" AGENT_EMAIL_PASSWORD=""
   uvicorn erasure_executor.main:app --host 0.0.0.0 --port 8080
   ```
   `ERASURE_EXECUTOR_AUTO_CREATE_SCHEMA=true` creates tables at boot, so `alembic upgrade` is
   optional in dev. Health check: `curl -s localhost:8080/healthz` → `{"ok":true}`.
4. **CLI** talks to the executor over HTTP:
   ```bash
   export IDERASE_EXECUTOR_URL=http://localhost:8080 IDERASE_AUTH_TOKEN=dev-token-change-me
   id-erase health
   id-erase profile create --name "Ada Lovelace" --city London --state CA --email ada@example.com
   ```

### Lint / test

- Executor tests (also `make test`): `cd packages/erasure-executor && python -m pytest tests/ -q`
  (215 tests; they mock all external connectors, so no Postgres/browser/network needed).
- CLI tests: `cd packages/erasure-cli && python -m pytest tests/ -q` (16 tests).
- Lint: `cd packages/erasure-executor && ruff check . && mypy src/`. Note: `ruff` and `mypy`
  currently report **pre-existing** errors in the committed code — that is the repo's baseline,
  not an environment problem.

### Non-obvious gotchas

- The uvicorn entrypoint `erasure_executor/main.py` builds the app **without** the catalog or
  scheduler (`build_app(config, session_factory, runner)`). Consequences when running the real
  service: creating a profile does **not** auto-create scan schedules, `id-erase schedule`
  shows "No schedules found", and `GET /v1/brokers` is empty. The catalog/scheduler wiring is
  only exercised in the unit tests, not by the running server.
- The Swagger UI at `/docs` cannot authenticate the protected endpoints (no OpenAPI security
  scheme is defined; its `authorization` header param is not sent by the browser). Use `curl`
  or the CLI with an `Authorization: Bearer dev-token-change-me` header instead. `/healthz` and
  `/metrics` are unauthenticated and work in the browser.
- Starting a real removal run (`POST /v1/runs`) executes **live** Chromium scraping of external
  broker sites as its first task, which will not succeed offline. Approval gates
  (`side_effects_require_approval`, `require_approval_first_broker`) only trigger after that
  first scrape step, so end-to-end runs need real outbound network.
