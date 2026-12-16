"""search_knowledge_base, get_service_catalog and find_similar_integrations tools."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import get_settings
from app.retrieval.search import search
from app.retrieval.store import connect, row_to_doc
from mcp_server.schemas import FindSimilarIntegrationsOutput, GetServiceCatalogOutput, SearchKnowledgeBaseOutput, ToolError
from mcp_server.tools.common import run_project_id, terms


def search_knowledge_base(query: str, project_id: str, category: str | None = None, top_k: int = 5) -> SearchKnowledgeBaseOutput:
    bound = run_project_id()
    if bound and project_id not in (bound, "global"):
        return SearchKnowledgeBaseOutput(ok=False, query=query, error=ToolError(code="forbidden", message="Project scope not permitted for this run"))
    try:
        res = search(query, project_id=None if project_id == "global" else project_id, category=category, top_k=top_k)
    except FileNotFoundError as exc:
        return SearchKnowledgeBaseOutput(ok=False, query=query, error=ToolError(code="index_missing", message=str(exc)))
    return SearchKnowledgeBaseOutput(ok=True, **res)


def load_catalog() -> dict[str, Any]:
    path = get_settings().sample_platform_dir / "service-catalog.json"
    return json.loads(path.read_text(encoding="utf-8"))


def get_service_catalog(domain: str | None = None, service_name: str | None = None, capability: str | None = None) -> GetServiceCatalogOutput:
    try:
        catalog = load_catalog()
    except Exception as exc:
        return GetServiceCatalogOutput(ok=False, error=ToolError(code="catalog_unavailable", message=str(exc)[:200]))
    services = catalog.get("services", [])
    out = []
    for s in services:
        if service_name and s["name"] != service_name:
            continue
        if capability:
            wanted = terms(capability)
            if not any(wanted & terms(c.replace("_", " ")) for c in s.get("capabilities", [])):
                continue
        out.append(s)
    if domain:
        # Domain filter keeps the domain's services plus the services they depend on (shared platform services).
        in_domain = [s for s in out if s.get("domain") == domain]
        deps = {d for s in in_domain for d in s.get("dependencies", [])}
        out = in_domain + [s for s in out if s["name"] in deps and s not in in_domain]
    return GetServiceCatalogOutput(ok=True, catalog_version=catalog.get("catalog_version"),
                                   services=[{**s, "evidence_id": f"catalog:{s['name']}"} for s in out])


def find_similar_integrations(integration_domain: str, required_capabilities: list[str]) -> FindSimilarIntegrationsOutput:
    try:
        with connect(readonly=True) as conn:
            docs = [row_to_doc(r) for r in conn.execute(
                "SELECT * FROM kb_documents WHERE project_scope='global' AND category='previous-integrations'")]
        catalog = load_catalog()
    except Exception as exc:
        return FindSimilarIntegrationsOutput(ok=False, error=ToolError(code="unavailable", message=str(exc)[:200]))
    wanted = {t for cap in required_capabilities for t in terms(cap.replace("_", " "))}
    results = []
    for d in docs:
        caps = d.get("capabilities") or []
        cap_terms = {t for c in caps for t in terms(c.replace("_", " "))}
        overlap = sorted(wanted & cap_terms)
        domain_match = (d.get("integration_domain") or "") == integration_domain
        score = (0.5 if domain_match else 0.0) + (0.5 * len(overlap) / len(wanted) if wanted else 0.0)
        if score <= 0:
            continue
        adapters = [s for s in catalog.get("services", []) if s.get("domain") == d.get("integration_domain")
                    and any(c.endswith("_adapter") for c in s.get("capabilities", []))]
        hits = search(f"{d['title']} reusable assets lessons learned scope delivered", top_k=3)
        excerpts = [r for r in hits["results"] if r["document_id"] == d["doc_id"]][:2]
        explanation = []
        if domain_match:
            explanation.append(f"same integration domain ({integration_domain})")
        if overlap:
            explanation.append("shared capability terms: " + ", ".join(overlap))
        results.append({
            "integration": d["title"],
            "document_id": d["doc_id"],
            "source_path": d["source_path"],
            "status": d["status"],
            "version": d["version"],
            "domain": d.get("integration_domain"),
            "capabilities": caps,
            "similarity": round(score, 3),
            "similarity_explanation": "; ".join(explanation),
            "implementation_references": [{"service": a["name"], "source_path": a["source_path"], "interfaces": a.get("interfaces", []),
                                           "evidence_id": f"catalog:{a['name']}"} for a in adapters],
            "evidence": excerpts,
        })
    results.sort(key=lambda r: r["similarity"], reverse=True)
    return FindSimilarIntegrationsOutput(ok=True, integrations=results)
