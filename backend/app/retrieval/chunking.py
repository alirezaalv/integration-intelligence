"""Heading-aware chunking: one chunk per section, long sections split on paragraph boundaries."""

from __future__ import annotations

import hashlib
from typing import Any

MAX_CHARS = 1400
MIN_CHARS = 80


def sha256(text: str | bytes) -> str:
    data = text.encode("utf-8") if isinstance(text, str) else text
    return hashlib.sha256(data).hexdigest()


def chunk_sections(doc_id: str, title: str, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    pending_small: dict[str, Any] | None = None
    for section in sections:
        text = section.get("text", "").strip()
        heading_path = " > ".join(section.get("heading_path") or []) or title
        if not text:
            continue
        parts: list[str] = []
        if len(text) <= MAX_CHARS:
            parts = [text]
        else:
            buf = ""
            for para in text.split("\n\n"):
                if buf and len(buf) + len(para) > MAX_CHARS:
                    parts.append(buf.strip())
                    buf = ""
                buf += para + "\n\n"
            if buf.strip():
                parts.append(buf.strip())
        for part in parts:
            chunk = {
                "section_heading": section.get("heading") or title,
                "heading_path": heading_path,
                "text": part,
                "line_start": section.get("line_start"),
                "line_end": section.get("line_end"),
                "page": section.get("page"),
                "section_id": section.get("section_id"),
            }
            # Merge very small sections into the next one so chunks carry enough context.
            if pending_small is not None:
                chunk["text"] = f"{pending_small['heading_path']}: {pending_small['text']}\n\n{chunk['text']}"
                chunk["line_start"] = pending_small["line_start"] or chunk["line_start"]
                pending_small = None
            if len(chunk["text"]) < MIN_CHARS:
                pending_small = chunk
                continue
            chunks.append(chunk)
    if pending_small is not None:
        chunks.append(pending_small)
    for i, c in enumerate(chunks):
        c["chunk_index"] = i
        c["chunk_id"] = f"{doc_id}::{i}"
        c["content_hash"] = sha256(c["text"])
    return chunks
