"""Retrieval index storage: SQLite (documents, chunks, FTS5) + optional Chroma vector collection."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.core.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_documents (
    doc_id TEXT PRIMARY KEY,
    source_path TEXT NOT NULL,
    project_scope TEXT NOT NULL DEFAULT 'global',
    kind TEXT NOT NULL DEFAULT 'knowledge',
    title TEXT,
    category TEXT,
    version TEXT,
    status TEXT,
    owner TEXT,
    doc_date TEXT,
    superseded_by TEXT,
    supersedes TEXT,
    integration_domain TEXT,
    capabilities TEXT,
    related_services TEXT,
    related_documents TEXT,
    content_hash TEXT NOT NULL,
    embedded INTEGER NOT NULL DEFAULT 0,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kb_chunks (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES kb_documents(doc_id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    section_heading TEXT,
    heading_path TEXT,
    text TEXT NOT NULL,
    line_start INTEGER,
    line_end INTEGER,
    page INTEGER,
    content_hash TEXT NOT NULL,
    project_scope TEXT NOT NULL,
    category TEXT,
    status TEXT,
    version TEXT,
    source_path TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_chunks_doc ON kb_chunks(doc_id);
CREATE INDEX IF NOT EXISTS ix_chunks_scope ON kb_chunks(project_scope);
CREATE VIRTUAL TABLE IF NOT EXISTS kb_chunks_fts USING fts5(
    chunk_id UNINDEXED, title, heading, text, tokenize = 'porter unicode61'
);
"""

_lock = threading.Lock()


def index_path() -> Path:
    return get_settings().index_db_path


@contextmanager
def connect(path: Path | None = None, readonly: bool = False) -> Iterator[sqlite3.Connection]:
    p = path or index_path()
    if readonly:
        if not p.exists():
            raise FileNotFoundError(f"Index not found at {p}. Run `make ingest`.")
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(p, timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        if not readonly:
            conn.commit()
    finally:
        conn.close()


def get_chroma_collection(create: bool = True):
    """Return the Chroma collection, or None if Chroma cannot be loaded."""
    try:
        import chromadb
        from chromadb.config import Settings as ChromaSettings
    except Exception:
        return None
    settings = get_settings()
    with _lock:
        client = chromadb.PersistentClient(path=str(settings.chroma_dir), settings=ChromaSettings(anonymized_telemetry=False))
        if create:
            return client.get_or_create_collection("kb_chunks", embedding_function=None, metadata={"hnsw:space": "cosine"})
        try:
            return client.get_collection("kb_chunks", embedding_function=None)
        except Exception:
            return None


def row_to_doc(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for key in ("capabilities", "related_services", "related_documents"):
        try:
            d[key] = json.loads(d.get(key) or "[]")
        except json.JSONDecodeError:
            d[key] = []
    return d
