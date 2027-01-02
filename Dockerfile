FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=10000 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY clients/web ./clients/web

# v5 cloud includes PostgreSQL persistence, browser workflows, artifact output,
# encrypted sync/vault support, and signed skill verification.
# Playwright's bundled Node needs libatomic1 before it can run --with-deps.
RUN apt-get update && \
    apt-get install -y --no-install-recommends libatomic1 && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --upgrade pip && \
    pip install ".[cloud,browser,artifacts,crypto,identity,calendar]" && \
    python -m playwright install --with-deps chromium

RUN useradd --create-home --uid 10001 iras && \
    mkdir -p /app/data /app/logs && chown -R iras:iras /app

USER iras
EXPOSE 10000

CMD ["python", "-m", "iras.cloud_api"]
