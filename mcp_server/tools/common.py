"""Shared helpers for MCP tools: run context, document lookup, text utilities."""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.core.security import is_within

STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with", "by", "is", "are", "be", "it", "this", "that",
        "can", "should", "must", "will", "does", "do", "not", "no", "via", "from", "as", "at", "its", "their", "has", "have", "existing"}


def allowed_repositories() -> dict[str, Path]:
    return {"harbor-platform": get_settings().sample_platform_dir}


def run_project_id() -> str | None:
    """Project the server process is bound to (set by the agent when it spawns the server)."""
    return os.environ.get("II_PROJECT_ID") or None


@dataclass
class DocumentRecord:
    id: str
    project_id: str
    filename: str
    path: Path
    kind: str
    media_type: str
    status: str


class DocumentAccessError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def get_document(document_id: str) -> DocumentRecord:
    settings = get_settings()
    db = settings.app_db_path
    if not db.exists():
        raise DocumentAccessError("not_found", "Application database not initialised")
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
    try:
        row = conn.execute("SELECT id, project_id, filename, path, kind, media_type, status FROM documents WHERE id=?",
                           (document_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise DocumentAccessError("not_found", f"Document {document_id} does not exist")
    rec = DocumentRecord(row[0], row[1], row[2], Path(row[3]), row[4], row[5], row[6])
    bound = run_project_id()
    if bound and rec.project_id != bound:
        raise DocumentAccessError("forbidden", "Document belongs to a different project")
    if rec.status != "active":
        raise DocumentAccessError("not_active", f"Document {document_id} is {rec.status}")
    if not is_within(settings.uploads_dir, rec.path) or not rec.path.is_file():
        raise DocumentAccessError("forbidden", "Document path is outside the approved upload area")
    return rec


def stem(word: str) -> str:
    w = word.lower()
    for suf in ("ations", "ation", "ions", "ion", "ings", "ing", "ies", "ers", "ed", "es", "er", "ly", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def terms(text: str) -> set[str]:
    return {stem(t) for t in re.findall(r"[A-Za-z][A-Za-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text)) if t.lower() not in STOP and len(t) > 2}


def norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()
