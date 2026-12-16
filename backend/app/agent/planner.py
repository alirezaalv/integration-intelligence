"""Investigation planning: turns selected skills' tool plans into concrete, budgeted tool calls."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from app.analysis.lexicon import config

CODE_FILTERS = ["*.cs", "*.ts", "*.tsx", "*.java", "*.py", "*.go", "*.js", "*.kt"]
PHASE_ORDER = ["discovery", "investigation", "followup", "verification", "done"]


def signature(tool: str, args: dict[str, Any]) -> str:
    return hashlib.sha1((tool + json.dumps(args, sort_keys=True, default=str)).encode(), usedforsecurity=False).hexdigest()[:16]


def make_call(tool: str, args: dict[str, Any], phase: str, skill: str, reason: str, priority: int = 2) -> dict[str, Any]:
    sig = signature(tool, args)
    return {"call_id": f"c-{sig[:10]}", "tool": tool, "args": args, "phase": phase, "skill": skill, "reason": reason,
            "priority": priority, "status": "pending", "signature": sig}


def _concept_label(concept: str) -> str:
    return {"create": "initiation", "read": "status", "cancel": "cancellation", "dedupe": "idempotency", "notify": "notifications",
            "receive_events": "webhooks", "sync": "synchronization", "changes": "change feed", "multi_institution": "multi institution",
            "tenant_config": "tenant configuration", "update": "update", "delete": "deletion", "list": "listing"}.get(concept, concept)


def required_capabilities(requirements: list[dict[str, Any]]) -> list[str]:
    caps = []
    for r in requirements:
        noun = (r.get("objects") or [""])[0]
        for c in r.get("concepts", []):
            caps.append(f"{noun} {_concept_label(c)}".strip())
    return list(dict.fromkeys(caps))[:20]


def capability_symbols(requirements: list[dict[str, Any]]) -> list[str]:
    symbols = []
    for r in requirements:
        noun = (r.get("objects") or ["item"])[0].capitalize()
        for c in r.get("concepts", []):
            for t in config()["actions"].get(c, {}).get("code_terms", []):
                symbols.append(t.replace("{Noun}", noun))
    return list(dict.fromkeys(symbols))


def discovery_calls(state: dict[str, Any], skills: list[Any]) -> list[dict[str, Any]]:
    calls = []
    docs = state.get("documents", [])
    domain = state.get("domain") or "general"
    for skill in skills:
        for step in skill.tool_plan:
            if step.get("phase", "discovery") != "discovery":
                continue
            tool = step["tool"]
            fe = step.get("for_each")
            if fe == "openapi_document":
                for d in docs:
                    if d["kind"] == "openapi":
                        calls.append(make_call(tool, {"document_id": d["id"]}, "discovery", skill.name, f"Parse API contract {d['filename']}", 1))
                continue
            if fe == "vendor_text_document":
                for d in docs:
                    if d["kind"] in {"vendor_doc", "vendor_clarification"}:
                        calls.append(make_call(tool, {"document_id": d["id"]}, "discovery", skill.name, f"Parse vendor document {d['filename']}", 1))
                continue
            args = _fill(step.get("args", {}), {"domain": domain, "required_capabilities": required_capabilities(state.get("business_requirements", [])),
                                                "project_id": state["project_id"]})
            if args is None:
                continue
            if tool == "search_knowledge_base":
                args.setdefault("project_id", state["project_id"])
                args["top_k"] = min(int(args.get("top_k", 5)), 8)
            calls.append(make_call(tool, args, "discovery", skill.name, step.get("reason") or _reason(tool, args), 2))
    return calls


def investigation_calls(state: dict[str, Any], skills: list[Any], draft: dict[str, Any]) -> list[dict[str, Any]]:
    """Second iteration: uses what discovery found (interfaces, auth flows, documentation gaps)."""
    calls: list[dict[str, Any]] = []
    results = state.get("tool_results", {})
    services = [s for c in state.get("tool_calls", []) if c["tool"] == "get_service_catalog" and c["status"] in {"done", "cached"}
                for s in results.get(c["call_id"], {}).get("services", [])]
    domain = state.get("domain")
    interfaces = list(dict.fromkeys(i for s in services if s.get("domain") == domain for i in s.get("interfaces", []) if i.endswith("Provider")))
    names = {s.name for s in skills}
    symbols = capability_symbols(state.get("business_requirements", []))
    if "authentication-analysis" in names:
        auth_step = next((st for st in skills if st.name == "authentication-analysis"), None)
        for step in auth_step.tool_plan if auth_step else []:
            if step["tool"] == "search_codebase" and step.get("merge_into") == "architecture-discovery":
                symbols += [t for t in step["args"]["query"].split("|")]
    terms = list(dict.fromkeys(interfaces + symbols))[:8]
    if terms and "architecture-discovery" in names:
        calls.append(make_call("search_codebase", {"query": "|".join(terms), "allowed_repository_id": "harbor-platform",
                                                   "file_filters": CODE_FILTERS, "max_results": 40, "context_lines": 6},
                               "investigation", "architecture-discovery",
                               f"Confirm interfaces from the catalog ({', '.join(interfaces) or 'none'}) and capability symbols in code", 1))
    if "authentication-analysis" in names:
        flows = draft.get("auth_flows") or ["vendor"]
        flow_txt = " ".join(re.sub(r"([a-z])([A-Z])", r"\1 \2", f).lower() for f in flows)
        calls.append(make_call("search_knowledge_base", {"query": f"vendor authentication standards {flow_txt} token lifecycle scopes credential storage tenant",
                                                         "project_id": state["project_id"], "category": "authentication", "top_k": 4},
                               "investigation", "authentication-analysis", "Retrieve authentication and tenant isolation standards", 2))
    if "gap-analysis" in names and draft.get("gap_topics"):
        cfg = config()["gap_checks"]
        topics = draft["gap_topics"]
        high = [t for t in topics if cfg.get(t, {}).get("severity") == "high"]
        other = [t for t in topics if t not in high]
        for group, label, prio in ((high, "high-severity", 1), (other, "medium-severity", 3)):
            if not group:
                continue
            query = " ".join(dict.fromkeys(w for t in group for w in cfg[t]["kb_query"].split()))[:480]
            calls.append(make_call("search_knowledge_base", {"query": query, "project_id": state["project_id"], "top_k": 8},
                                   "investigation", "gap-analysis", f"Find internal standards and incidents for {label} gaps: {', '.join(group)}", prio))
    if "integration-planning" in names:
        step = next((st for s in skills if s.name == "integration-planning" for st in s.tool_plan), None)
        if step:
            calls.append(make_call("search_knowledge_base", {**step["args"], "project_id": state["project_id"]}, "investigation",
                                   "integration-planning", "Retrieve rollout, monitoring and certification guidance", 3))
    return calls


def followup_calls(state: dict[str, Any], draft: dict[str, Any]) -> list[dict[str, Any]]:
    calls = []
    if draft.get("status_type"):
        calls.append(make_call("search_codebase", {"query": f"enum {draft['status_type']}", "allowed_repository_id": "harbor-platform",
                                                   "file_filters": CODE_FILTERS, "max_results": 3, "context_lines": 10},
                               "followup", "architecture-discovery",
                               f"Vendor exposes a status enum; read internal {draft['status_type']} to check mapping coverage", 1))
    for conflict in draft.get("unresolved_conflicts", []):
        calls.append(make_call("search_knowledge_base", {"query": conflict["superseded_by"], "project_id": state["project_id"], "top_k": 3},
                               "followup", "gap-analysis", f"Deprecated {conflict['document_id']} retrieved; fetch superseding {conflict['superseded_by']}", 1))
    return calls


def _fill(args: dict[str, Any], values: dict[str, Any]) -> dict[str, Any] | None:
    out = {}
    for k, v in args.items():
        if isinstance(v, str) and v.startswith("{") and v.endswith("}") and v.count("{") == 1:
            key = v[1:-1]
            if key not in values:
                return None
            out[k] = values[key]
        elif isinstance(v, str) and "{" in v:
            try:
                out[k] = v.format(**values)
            except KeyError:
                return None
        else:
            out[k] = v
    return out


def _reason(tool: str, args: dict[str, Any]) -> str:
    return {
        "get_service_catalog": f"List internal services for domain '{args.get('domain')}'",
        "find_similar_integrations": f"Find previous {args.get('integration_domain')} integrations",
        "search_knowledge_base": f"Search knowledge base: {str(args.get('query'))[:60]}",
    }.get(tool, tool)
