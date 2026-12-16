# Integration Intelligence — developer commands.
SHELL := /bin/bash
ROOT := $(CURDIR)
PY := $(ROOT)/backend/.venv/bin/python
export PYTHONPATH := $(ROOT)/backend:$(ROOT)

.PHONY: help setup dev backend frontend demo ingest reindex retrieval-test test test-backend test-frontend test-e2e eval lint format build reset-demo secret-scan

help: ## List targets
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

setup: ## Install backend + frontend dependencies, create .env, migrate and build the index
	@command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
	@command -v pnpm >/dev/null || { echo "pnpm is required: https://pnpm.io/installation"; exit 1; }
	@command -v rg >/dev/null || echo "warning: ripgrep (rg) not found; code search falls back to a slower Python scan"
	@test -f .env || cp .env.example .env
	cd backend && uv sync --frozen
	cd frontend && pnpm install --frozen-lockfile
	$(PY) -c "from app.db import init_db; init_db()"
	$(MAKE) ingest

dev: ## Run backend (:8000) and frontend (:3000) together
	@trap 'kill 0' INT TERM EXIT; \
	$(MAKE) backend & \
	$(MAKE) frontend & \
	wait

backend: ## Run the FastAPI backend with reload
	cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app --reload-dir ../mcp_server

frontend: ## Run the Next.js frontend
	cd frontend && pnpm dev --port 3000

demo: ## Index, run both demo analyses end to end, then start the app
	$(MAKE) ingest
	$(PY) scripts/seed_demo.py
	$(MAKE) dev

ingest: ## Index the knowledge base (skips unchanged documents)
	$(PY) -m app.retrieval.ingest

reindex: ## Rebuild every knowledge-base document
	$(PY) -m app.retrieval.ingest --force

retrieval-test: ## Run labelled retrieval queries and print Recall@5 / MRR
	$(PY) scripts/retrieval_test.py

test: test-backend test-frontend ## Backend + frontend unit/integration tests

test-backend: ## Pytest (unit + integration, includes MCP stdio and end-to-end agent runs)
	cd backend && .venv/bin/pytest -q

test-frontend: ## Vitest component tests
	cd frontend && pnpm test

test-e2e: ## Playwright journey (starts backend and frontend itself)
	cd frontend && pnpm exec playwright test

eval: ## Run the evaluation suite against the real workflow; writes evaluations/reports/*.json
	$(PY) -m evaluations.runner

lint: ## Ruff + ESLint + TypeScript
	cd backend && .venv/bin/ruff check app ../mcp_server ../evaluations ../scripts tests
	cd frontend && pnpm lint && pnpm exec tsc --noEmit

format: ## Auto-fix lint issues where safe
	cd backend && .venv/bin/ruff check --fix app ../mcp_server ../evaluations ../scripts tests

build: ## Production build of the frontend
	cd frontend && pnpm build

reset-demo: ## Delete local database, uploads and index, then rebuild the index
	rm -rf data/app.db data/app.db-* data/uploads data/index.sqlite data/index.sqlite-* data/chroma
	$(PY) -c "from app.db import init_db; init_db()"
	$(MAKE) ingest

secret-scan: ## Look for committed secrets and local data that must not be committed
	$(PY) scripts/secret_scan.py
