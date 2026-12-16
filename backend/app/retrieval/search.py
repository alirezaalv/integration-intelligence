"""Hybrid retrieval: scope filters → FTS5 BM25 + Chroma vectors → Reciprocal Rank Fusion → dedupe → budget."""

from __future__ import annotations

import re
from typing import Any

from app.core.config import get_settings
from app.core.tokens import estimate_tokens
from app.retrieval.embeddings import embed
from app.retrieval.store import connect, get_chroma_collection

RRF_K = 60
DEPRECATED_PENALTY = 0.5
STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "for", "on", "with", "by", "is", "are", "be", "we", "our", "it", "this",
    "that", "how", "what", "which", "do", "does", "should", "can", "from", "as", "at", "into", "about", "need", "needs",
}


def fts_query(query: str) -> str:
    terms = [t for t in re.findall(r"[A-Za-z0-9]+", query.lower()) if t not in STOPWORDS and len(t) > 1]
    return " OR ".join(f'"{t}"' for t in dict.fromkeys(terms))


def _scope_sql(project_id: str | None, category: str | None) -> tuple[str, list[Any]]:
    scopes = ["global"] + ([project_id] if project_id else [])
    sql = f"c.project_scope IN ({','.join('?' * len(scopes))})"
    params: list[Any] = list(scopes)
    if category:
        sql += " AND c.category = ?"
        params.append(category)
    return sql, params


def lexical_search(query: str, project_id: str | None, category: str | None, limit: int) -> list[dict[str, Any]]:
    q = fts_query(query)
    if not q:
        return []
    where, params = _scope_sql(project_id, category)
    with connect(readonly=True) as conn:
        rows = conn.execute(
            f"""SELECT c.*, d.title, d.kind, d.superseded_by, d.owner, d.doc_date, bm25(kb_chunks_fts, 0.0, 2.0, 3.0, 1.0) AS score
                FROM kb_chunks_fts JOIN kb_chunks c ON c.chunk_id = kb_chunks_fts.chunk_id
                JOIN kb_documents d ON d.doc_id = c.doc_id
                WHERE kb_chunks_fts MATCH ? AND {where}
                ORDER BY score LIMIT ?""",
            [q, *params, limit],
        ).fetchall()
    return [dict(r) for r in rows]


def vector_search(query: str, project_id: str | None, category: str | None, limit: int) -> tuple[list[dict[str, Any]], str | None]:
    collection = get_chroma_collection(create=False)
    if collection is None:
        return [], "vector collection not available"
    try:
        if collection.count() == 0:
            return [], "vector collection is empty"
    except Exception as exc:
        return [], f"vector collection error: {exc}"
    vectors = embed([query], kind="query", timeout=20)
    if not vectors:
        return [], "query embedding unavailable (Ollama not reachable or model missing)"
    scopes = ["global"] + ([project_id] if project_id else [])
    where: dict[str, Any] = {"project_scope": {"$in": scopes}}
    if category:
        where = {"$and": [where, {"category": category}]}
    res = collection.query(query_embeddings=vectors, n_results=limit, where=where, include=["distances"])
    ids = res.get("ids", [[]])[0]
    dists = res.get("distances", [[]])[0]
    if not ids:
        return [], None
    with connect(readonly=True) as conn:
        placeholders = ",".join("?" * len(ids))
        rows = {r["chunk_id"]: dict(r) for r in conn.execute(
            f"""SELECT c.*, d.title, d.kind, d.superseded_by, d.owner, d.doc_date FROM kb_chunks c JOIN kb_documents d ON d.doc_id=c.doc_id
                WHERE c.chunk_id IN ({placeholders})""", ids)}
    out = []
    for cid, dist in zip(ids, dists, strict=False):
        if cid in rows:  # scope is re-checked by the SQL join + where filter above
            r = rows[cid]
            r["score"] = 1.0 - float(dist)
            out.append(r)
    return out, None


def search(query: str, project_id: str | None = None, category: str | None = None, top_k: int | None = None,
           mode: str | None = None, max_tokens: int | None = None) -> dict[str, Any]:
    settings = get_settings()
    top_k = min(top_k or settings.max_retrieved_documents, settings.max_retrieved_documents)
    requested = mode or settings.retrieval_mode
    pool = max(top_k * 4, 20)

    lexical = lexical_search(query, project_id, category, pool)
    vector: list[dict[str, Any]] = []
    fallback_reason = None
    if requested == "hybrid":
        vector, fallback_reason = vector_search(query, project_id, category, pool)
    if requested == "hybrid" and fallback_reason is None and not vector:
        fallback_reason = "no vector matches in scope (documents may not be embedded; run make ingest)"
    active_mode = "hybrid" if requested == "hybrid" and fallback_reason is None else "lexical"

    fused: dict[str, dict[str, Any]] = {}
    for source, results in (("lexical", lexical), ("vector", vector)):
        for rank, r in enumerate(results, start=1):
            entry = fused.setdefault(r["chunk_id"], {**r, "rrf": 0.0, "ranks": {}})
            entry["rrf"] += 1.0 / (RRF_K + rank)
            entry["ranks"][source] = rank
    for e in fused.values():
        e["deprecated"] = (e.get("status") or "").lower() in {"deprecated", "superseded", "retired"}
        e["final_score"] = e["rrf"] * (DEPRECATED_PENALTY if e["deprecated"] else 1.0)

    ranked = sorted(fused.values(), key=lambda e: e["final_score"], reverse=True)
    # Deduplicate: at most 2 chunks per document, identical text removed.
    per_doc: dict[str, int] = {}
    seen_hash: set[str] = set()
    results = []
    budget = max_tokens or settings.max_context_tokens // 4
    used = 0
    for e in ranked:
        if e["content_hash"] in seen_hash or per_doc.get(e["doc_id"], 0) >= 2:
            continue
        excerpt = e["text"] if len(e["text"]) <= 900 else e["text"][:900] + " …"
        cost = estimate_tokens(excerpt)
        if used + cost > budget and results:
            break
        used += cost
        seen_hash.add(e["content_hash"])
        per_doc[e["doc_id"]] = per_doc.get(e["doc_id"], 0) + 1
        results.append(_result(e, excerpt, len(results) + 1))
        if len(results) >= top_k:
            break
    # Deprecated sources that would have ranked within top_k without the down-ranking penalty are reported separately,
    # so the agent can surface the conflict without treating superseded guidance as current context.
    returned = {r["document_id"] for r in results}
    by_raw = sorted(fused.values(), key=lambda e: e["rrf"], reverse=True)[:top_k]
    superseded, seen_docs = [], set()
    for e in by_raw:
        if e["deprecated"] and e["doc_id"] not in returned and e["doc_id"] not in seen_docs:
            seen_docs.add(e["doc_id"])
            superseded.append(_result(e, e["text"][:600], 0))
    return {
        "query": query,
        "retrieval_mode": active_mode,
        "superseded_matches": superseded,
        "requested_mode": requested,
        "fallback_reason": fallback_reason,
        "lexical_candidates": len(lexical),
        "vector_candidates": len(vector),
        "context_tokens": used,
        "results": results,
    }


def _result(e: dict[str, Any], excerpt: str, rank: int) -> dict[str, Any]:
    return {
        "evidence_id": f"kb:{e['chunk_id']}",
        "chunk_id": e["chunk_id"],
        "document_id": e["doc_id"],
        "title": e.get("title"),
        "section": e.get("heading_path") or e.get("section_heading"),
        "source_path": e.get("source_path"),
        "category": e.get("category"),
        "version": e.get("version"),
        "status": e.get("status"),
        "deprecated": e["deprecated"],
        "superseded_by": e.get("superseded_by"),
        "project_scope": e.get("project_scope"),
        "line_start": e.get("line_start"),
        "line_end": e.get("line_end"),
        "page": e.get("page"),
        "excerpt": excerpt,
        "rank": rank,
        "scores": {"rrf": round(e["rrf"], 5), "final": round(e["final_score"], 5), **{f"{k}_rank": v for k, v in e["ranks"].items()}},
    }
