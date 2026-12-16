"""Explicit context management: categorised, deduplicated, prioritised evidence with a token budget."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.lexicon import config
from app.core.tokens import estimate_tokens
from app.schemas import Constraint, Requirement

CATEGORIES = ["business_requirements", "vendor_documentation", "internal_architecture", "code_evidence", "service_catalog",
              "historical_decisions", "human_clarifications"]
KB_CATEGORY_MAP = {"architecture": "internal_architecture", "decisions": "historical_decisions", "previous-integrations": "historical_decisions",
                   "incident-reports": "historical_decisions", "standards": "internal_architecture", "authentication": "internal_architecture",
                   "vendor": "vendor_documentation"}


def done_calls(state: dict[str, Any], tool: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    res = state.get("tool_results", {})
    return [(c, res[c["call_id"]]) for c in state.get("tool_calls", []) if c["tool"] == tool and c["status"] in {"done", "cached"} and c["call_id"] in res]


def build_analysis_context(state: dict[str, Any]) -> dict[str, Any]:
    """Collect tool results into the structured input of the deterministic analyzers."""
    docs = {d["id"]: d for d in state.get("documents", [])}
    openapi = [r for _, r in done_calls(state, "parse_openapi")]
    doc_results = [r for _, r in done_calls(state, "parse_document")]
    services: dict[str, dict[str, Any]] = {}
    for _, r in done_calls(state, "get_service_catalog"):
        for s in r.get("services", []):
            services[s["name"]] = s
    code: dict[str, dict[str, Any]] = {}
    for c, r in done_calls(state, "search_codebase"):
        for m in r.get("matches", []):
            prev = code.get(m["evidence_id"])
            if prev is None or len(m["snippet"]) > len(prev["snippet"]):
                code[m["evidence_id"]] = {**m, "call_id": c["call_id"]}
    similar = []
    for _, r in done_calls(state, "find_similar_integrations"):
        similar.extend(r.get("integrations", []))
    kb_flat: dict[str, dict[str, Any]] = {}
    kb_by_topic: dict[str, list[dict[str, Any]]] = {}
    gap_cfg = config()["gap_checks"]
    retrieval_modes = set()
    fallback = None
    for c, r in done_calls(state, "search_knowledge_base"):
        retrieval_modes.add(r.get("retrieval_mode"))
        fallback = fallback or r.get("fallback_reason")
        for item in r.get("results", []) + r.get("superseded_matches", []):
            kb_flat.setdefault(item["evidence_id"], item)
        if c["skill"] == "authentication-analysis":
            kb_by_topic.setdefault("auth", []).extend(r.get("results", []))
        if c["skill"] == "integration-planning":
            kb_by_topic.setdefault("planning", []).extend(r.get("results", []))
        if c["skill"] == "gap-analysis":
            for item in r.get("results", []):
                text = f"{item.get('title', '')} {item.get('section', '')} {item.get('excerpt', '')}"
                for topic, spec in gap_cfg.items():
                    pat = spec.get("incident_match")
                    if pat and re.search(pat, text, re.I):
                        kb_by_topic.setdefault(topic, []).append(item)
    validation = {}
    for _, r in done_calls(state, "validate_evidence"):
        validation = {"claims": {c["claim_id"]: c for c in r.get("claims", [])},
                      "evidence_valid": {e["evidence_id"]: bool(e["exists"] and e["location_valid"]) for e in r.get("evidence", [])},
                      "summary": r.get("summary", {})}
    return {
        "project_id": state["project_id"],
        "domain": state.get("domain"),
        "domain_label": state.get("domain_label"),
        "intent": state.get("intent"),
        "intent_explanation": (state.get("intent_info") or {}).get("explanation", ""),
        "requirements": [Requirement(**r) for r in state.get("business_requirements", [])],
        "constraints": [Constraint(**c) for c in state.get("business_constraints", [])],
        "objectives": state.get("objectives", []),
        "success_criteria": state.get("success_criteria", []),
        "doc_kinds": {i: d["kind"] for i, d in docs.items()},
        "openapi_results": openapi,
        "doc_results": doc_results,
        "catalog_services": list(services.values()),
        "code_matches": list(code.values()),
        "similar": similar,
        "kb_results_flat": _prefer_current(list(kb_flat.values())),
        "kb_by_topic": {k: _dedupe(v) for k, v in kb_by_topic.items()},
        "validation": validation,
        "reviews": state.get("reviews", []),
        "retrieval_modes": sorted(m for m in retrieval_modes if m),
        "retrieval_fallback_reason": fallback,
    }


def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen, out = set(), []
    for i in items:
        if i["evidence_id"] not in seen:
            seen.add(i["evidence_id"])
            out.append(i)
    return _prefer_current(out)


def _prefer_current(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Approved/current sources first; deprecated ones are kept (for conflict detection) but ranked last."""
    return sorted(items, key=lambda i: (bool(i.get("deprecated")), i.get("rank", 99)))


def context_categories(ctx: dict[str, Any], budget_tokens: int) -> dict[str, Any]:
    """Categorised context for prompts and observability, trimmed per category to fit the budget."""
    cats: dict[str, list[dict[str, Any]]] = {c: [] for c in CATEGORIES}
    for r in ctx["requirements"]:
        cats["business_requirements"].append({"id": r.id, "text": f"{r.id} [{r.priority}] {r.text}"})
    for res in ctx["openapi_results"]:
        for op in res.get("operations", []):
            cats["vendor_documentation"].append({"id": op["evidence_id"], "text": f"{op['method']} {op['path']}: {op['summary']}"})
        for w in res.get("webhooks", []):
            cats["vendor_documentation"].append({"id": w["evidence_id"], "text": f"webhook {w['name']}: {w['summary']}"})
    for res in ctx["doc_results"]:
        target = "human_clarifications" if ctx["doc_kinds"].get(res["document_id"]) == "vendor_clarification" else "vendor_documentation"
        for s in res.get("sections", []):
            cats[target].append({"id": s["evidence_id"], "text": f"{' > '.join(s['heading_path'])}: {s['text'][:400]}"})
    for s in ctx["catalog_services"]:
        cats["service_catalog"].append({"id": f"catalog:{s['name']}", "text": f"{s['name']} ({s.get('domain')}): {', '.join(s.get('capabilities', []))}"})
    for m in ctx["code_matches"]:
        cats["code_evidence"].append({"id": m["evidence_id"], "text": f"{m['path']}:{m['line']} {m.get('symbol') or ''} {m['snippet'][:300]}"})
    for k in ctx["kb_results_flat"]:
        cat = KB_CATEGORY_MAP.get(k.get("category") or "", "internal_architecture")
        status = " (DEPRECATED)" if k.get("deprecated") else ""
        cats[cat].append({"id": k["evidence_id"], "text": f"{k.get('title')}{status} — {k.get('section')}: {k.get('excerpt', '')[:400]}"})
    per_cat = max(200, budget_tokens // len(CATEGORIES))
    stats, trimmed = {}, {}
    total = 0
    for name, items in cats.items():
        seen, kept, used = set(), [], 0
        for it in items:
            if it["id"] in seen:
                continue
            seen.add(it["id"])
            cost = estimate_tokens(it["text"])
            if used + cost > per_cat:
                continue
            kept.append(it)
            used += cost
        trimmed[name] = kept
        stats[name] = {"items": len(items), "kept": len(kept), "tokens": used}
        total += used
    return {"categories": trimmed, "stats": stats, "total_tokens": total, "budget_tokens": budget_tokens}


def render_context(cats: dict[str, Any]) -> str:
    parts = []
    for name, items in cats["categories"].items():
        if not items:
            continue
        parts.append(f"## {name}\n" + "\n".join(f"- [{i['id']}] {i['text']}" for i in items))
    return "\n\n".join(parts)
