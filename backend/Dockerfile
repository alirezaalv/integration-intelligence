# Build context: repository root (see docker-compose.yml)
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ripgrep && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

WORKDIR /app
COPY backend ./backend
COPY mcp_server ./mcp_server
COPY skills ./skills
COPY knowledge_base ./knowledge_base
COPY sample_platform ./sample_platform
COPY vendor_examples ./vendor_examples
COPY evaluations ./evaluations
COPY scripts ./scripts

ENV PYTHONPATH=/app/backend:/app \
    DATA_DIR=/data \
    PATH=/app/backend/.venv/bin:$PATH
RUN useradd --create-home app && mkdir -p /data && chown app /data
USER app
EXPOSE 8000
WORKDIR /app/backend
CMD ["sh", "-c", "python -m app.retrieval.ingest && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
