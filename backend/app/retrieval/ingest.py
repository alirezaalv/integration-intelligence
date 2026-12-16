"""Discover, parse, chunk, embed and index documents (knowledge base and project uploads)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.parsers.documents import parse_file
from app.retrieval.chunking import chunk_sections, sha256
from app.retrieval.embeddings import embed
from app.retrieval.store import connect, get_chroma_collection

log = logging.getLogger(__name__)
KB_SUFFIXES = {".md", ".markdown", ".txt", ".pdf"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def discover_knowledge_documents(root: Path | None = None) -> list[Path]:
    root = root or get_settings().knowledge_base_dir
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in KB_SUFFIXES and not p.name.startswith("."))


def _delete_doc(conn, collection, doc_id: str) -> None:
    ids = [r["chunk_id"] for r in conn.execute("SELECT chunk_id FROM kb_chunks WHERE doc_id=?", (doc_id,))]
    if ids:
        conn.executemany("DELETE FROM kb_chunks_fts WHERE chunk_id=?", [(i,) for i in ids])
        if collection is not None:
            try:
                collection.delete(ids=ids)
            except Exception as exc:
                log.warning("Chroma delete failed for %s: %s", doc_id, exc)
    conn.execute("DELETE FROM kb_chunks WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM kb_documents WHERE doc_id=?", (doc_id,))


def _has_vectors(collection, doc_id: str) -> bool:
    """The SQLite flag alone is not proof: the vector store may have been deleted or rebuilt separately."""
    if collection is None:
        return False
    try:
        return bool(collection.get(ids=[f"{doc_id}::0"], include=[])["ids"])
    except Exception:
        return False


def index_document(conn, collection, *, doc_id: str, path: Path, source_path: str, project_scope: str, kind: str,
                   use_embeddings: bool, force: bool = False, extra_meta: dict[str, Any] | None = None) -> dict[str, Any]:
    raw = path.read_bytes()
    content_hash = sha256(raw)
    existing = conn.execute("SELECT content_hash, embedded FROM kb_documents WHERE doc_id=?", (doc_id,)).fetchone()
    if existing and existing["content_hash"] == content_hash and not force and (not use_embeddings or (existing["embedded"] and _has_vectors(collection, doc_id))):
        return {"doc_id": doc_id, "action": "unchanged"}

    parsed = parse_file(path)
    meta = {**parsed.get("front_matter", {}), **(extra_meta or {})}
    title = str(meta.get("title") or parsed.get("title") or path.stem)
    chunks = chunk_sections(doc_id, title, parsed["sections"])
    _delete_doc(conn, collection, doc_id)
    now = _now()
    status = str(meta.get("status", "approved")).lower()
    category = str(meta.get("category") or path.parent.name)
    version = str(meta.get("version", "1"))
    conn.execute(
        """INSERT INTO kb_documents (doc_id, source_path, project_scope, kind, title, category, version, status, owner, doc_date,
           superseded_by, supersedes, integration_domain, capabilities, related_services, related_documents, content_hash,
           embedded, chunk_count, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (doc_id, source_path, project_scope, kind, title, category, version, status, meta.get("owner"), str(meta.get("date", "")),
         meta.get("superseded_by"), meta.get("supersedes"), meta.get("integration_domain"),
         json.dumps(meta.get("capabilities") or []), json.dumps(meta.get("related_services") or []),
         json.dumps(meta.get("related_documents") or []), content_hash, 0, len(chunks), now),
    )
    rows = []
    for c in chunks:
        rows.append((c["chunk_id"], doc_id, c["chunk_index"], c["section_heading"], c["heading_path"], c["text"], c["line_start"],
                     c["line_end"], c["page"], c["content_hash"], project_scope, category, status, version, source_path, now))
    conn.executemany("INSERT INTO kb_chunks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.executemany("INSERT INTO kb_chunks_fts (chunk_id, title, heading, text) VALUES (?,?,?,?)",
                     [(c["chunk_id"], title, c["heading_path"], c["text"]) for c in chunks])

    embedded = False
    if use_embeddings and collection is not None and chunks:
        vectors = embed([f"{title}\n{c['heading_path']}\n{c['text']}" for c in chunks])
        if vectors:
            collection.upsert(
                ids=[c["chunk_id"] for c in chunks],
                embeddings=vectors,
                documents=[c["text"] for c in chunks],
                metadatas=[{"doc_id": doc_id, "project_scope": project_scope, "category": category, "status": status} for c in chunks],
            )
            embedded = True
    conn.execute("UPDATE kb_documents SET embedded=? WHERE doc_id=?", (1 if embedded else 0, doc_id))
    return {"doc_id": doc_id, "action": "indexed", "chunks": len(chunks), "embedded": embedded}


def kb_doc_id(path: Path, root: Path) -> str:
    """Stable id from front matter `id` when present, else from the relative path."""
    from app.parsers.documents import split_front_matter

    if path.suffix.lower() in {".md", ".markdown"}:
        meta, _, _ = split_front_matter(path.read_text(encoding="utf-8", errors="replace"))
        if meta.get("id"):
            return str(meta["id"])
    return "kb-" + str(path.relative_to(root)).replace("/", "-").rsplit(".", 1)[0]


def ingest_knowledge_base(force: bool = False, use_embeddings: bool | None = None) -> dict[str, Any]:
    settings = get_settings()
    root = settings.knowledge_base_dir
    if use_embeddings is None:
        use_embeddings = settings.retrieval_mode == "hybrid"
    collection = get_chroma_collection() if use_embeddings else None
    results = []
    seen: set[str] = set()
    with connect() as conn:
        for path in discover_knowledge_documents(root):
            doc_id = kb_doc_id(path, root)
            seen.add(doc_id)
            rel = str(path.relative_to(settings.knowledge_base_dir.parent))
            results.append(index_document(conn, collection, doc_id=doc_id, path=path, source_path=rel, project_scope="global",
                                          kind="knowledge", use_embeddings=use_embeddings, force=force))
        stale = [r["doc_id"] for r in conn.execute("SELECT doc_id FROM kb_documents WHERE project_scope='global'") if r["doc_id"] not in seen]
        for doc_id in stale:
            _delete_doc(conn, collection, doc_id)
    embedded = sum(1 for r in results if r.get("embedded"))
    return {
        "documents": len(results),
        "indexed": sum(1 for r in results if r["action"] == "indexed"),
        "unchanged": sum(1 for r in results if r["action"] == "unchanged"),
        "deleted": len(stale),
        "embedded_now": embedded,
        "embeddings_requested": use_embeddings,
        "results": results,
    }


def index_project_document(doc_id: str, path: Path, project_id: str, kind: str, title: str, status: str = "approved",
                           force: bool = False) -> dict[str, Any]:
    settings = get_settings()
    use_embeddings = settings.retrieval_mode == "hybrid"
    collection = get_chroma_collection() if use_embeddings else None
    rel = str(path.relative_to(settings.data_dir.parent)) if settings.data_dir.parent in path.parents else path.name
    with connect() as conn:
        return index_document(conn, collection, doc_id=doc_id, path=path, source_path=rel, project_scope=project_id, kind=kind,
                              use_embeddings=use_embeddings, force=force,
                              extra_meta={"title": title, "category": "vendor", "status": status, "version": "uploaded"})


def remove_document(doc_id: str) -> None:
    collection = get_chroma_collection()
    with connect() as conn:
        _delete_doc(conn, collection, doc_id)


def reset_index() -> None:
    settings = get_settings()
    import shutil

    for p in (settings.index_db_path, Path(str(settings.index_db_path) + "-wal"), Path(str(settings.index_db_path) + "-shm")):
        if p.exists():
            p.unlink()
    if settings.chroma_dir.exists():
        shutil.rmtree(settings.chroma_dir)


def index_stats() -> dict[str, Any]:
    from app.retrieval.embeddings import embedding_status

    with connect() as conn:
        docs = conn.execute("SELECT COUNT(*) c, SUM(embedded) e, SUM(chunk_count) ch FROM kb_documents WHERE project_scope='global'").fetchone()
        cats = conn.execute("SELECT category, COUNT(*) c FROM kb_documents WHERE project_scope='global' GROUP BY category").fetchall()
    return {
        "documents": docs["c"] or 0,
        "embedded_documents": docs["e"] or 0,
        "chunks": docs["ch"] or 0,
        "categories": {r["category"]: r["c"] for r in cats},
        "embedding_status": embedding_status(),
        "configured_mode": get_settings().retrieval_mode,
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-index every document")
    ap.add_argument("--reset", action="store_true", help="delete the index before ingesting")
    ap.add_argument("--lexical", action="store_true", help="skip embeddings")
    args = ap.parse_args()
    if args.reset:
        reset_index()
    out = ingest_knowledge_base(force=args.force, use_embeddings=False if args.lexical else None)
    out.pop("results")
    print(json.dumps(out, indent=2))
    print(json.dumps(index_stats(), indent=2))
