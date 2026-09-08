FROM python:3.11-slim AS base

RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 libxslt1.1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 erasure
WORKDIR /app

COPY pyproject.toml .
RUN mkdir -p src && pip install --no-cache-dir .

# Install Playwright browsers to a shared path. The image installs as root but
# runs as `erasure`, so a default per-user cache would be unreachable at runtime.
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN pip install playwright && playwright install chromium --with-deps \
    && chmod -R a+rX /ms-playwright

COPY src/ src/
COPY alembic.ini .

RUN mkdir -p /artifacts && chown -R erasure:erasure /app /artifacts
USER erasure

ENV PYTHONPATH=/app/src
EXPOSE 8080

CMD ["uvicorn", "erasure_executor.main:app", "--host", "0.0.0.0", "--port", "8080"]
