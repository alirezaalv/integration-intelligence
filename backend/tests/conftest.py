"""Test setup: every test session uses its own data directory and lexical retrieval (no network needed)."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_DATA = tempfile.mkdtemp(prefix="ii-test-")
os.environ.update({"DATA_DIR": _DATA, "RETRIEVAL_MODE": "lexical", "ANALYSIS_MODE": "deterministic", "ALLOW_REMOTE_LLM": "false",
                   "ANTHROPIC_API_KEY": ""})
for p in (str(REPO_ROOT / "backend"), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _index() -> None:
    from app.db import init_db
    from app.retrieval.ingest import ingest_knowledge_base

    init_db()
    ingest_knowledge_base(use_embeddings=False)


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


def make_project(files: list[str], prompt: str, name: str = "test") -> str:
    from app.services import projects as svc

    p = svc.create_project(name, prompt)
    for rel in files:
        path = REPO_ROOT / rel
        svc.add_document(p.id, path.name, path.read_bytes(), source="test")
    return p.id


PAY_PROMPT = ("We want to integrate a new payment provider into our existing platform. Customers should be able to initiate transfers, "
              "track their status, cancel pending transfers and receive notifications. We need to support multiple financial institutions.")
PAY_DOCS = [f"vendor_examples/payments/{n}" for n in ("openapi.yaml", "business-requirements.md", "authentication.md", "webhooks.md",
                                                       "certification.md")]
CRM_PROMPT = ("We want to integrate Orbit CRM so that Harbor customer profiles stay in sync with the CRM our tenants use. We need to create "
              "and update contacts without creating duplicates, pull changes made in the CRM and support tenant-specific configuration.")
CRM_DOCS = [f"vendor_examples/crm/{n}" for n in ("openapi.yaml", "business-requirements.md", "authentication.md", "synchronization.md")]
