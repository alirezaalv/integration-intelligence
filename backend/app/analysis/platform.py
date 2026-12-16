"""Internal platform analysis: capabilities, component decisions, dependencies (from catalog, code and KB evidence)."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.evidence import EvidenceRegistry
from app.analysis.lexicon import config
from app.analysis.vendor import VendorModel
from app.schemas import ComponentDecision, Evidence, PlatformCapability


def _cap_terms(cap: str) -> str:
    return cap.replace("_", " ").lower()


def register_catalog(services: list[dict[str, Any]], registry: EvidenceRegistry) -> None:
    for s in services:
        registry.add(Evidence(evidence_id=f"catalog:{s['name']}", source_type="catalog", title=s["name"], source_path="service-catalog.json",
                              location=f"services[{s['name']}]", status=s.get("lifecycle"),
                              excerpt=f"{s['description']} Capabilities: {', '.join(s.get('capabilities', []))}. Owner: {s.get('owner')}.",
                              tool="get_service_catalog"))


def register_code(matches: list[dict[str, Any]], registry: EvidenceRegistry, call_id: str | None = None) -> None:
    for m in matches:
        registry.add(Evidence(evidence_id=m["evidence_id"], source_type="code", title=m["path"].split("/")[-1], source_path=f"sample_platform/{m['path']}",
                              location=f"line {m['line']}" + (f" ({m['symbol_kind']} {m['symbol']})" if m.get("symbol") else ""),
                              excerpt=m["snippet"], tool="search_codebase", call_id=call_id))


def register_kb(results: list[dict[str, Any]], registry: EvidenceRegistry, call_id: str | None = None) -> None:
    for r in results:
        registry.add(Evidence(evidence_id=r["evidence_id"], source_type="knowledge", title=r.get("title") or r["document_id"],
                              source_path=r.get("source_path"), location=(r.get("section") or "") + (f" (lines {r['line_start']}-{r['line_end']})" if r.get("line_start") else ""),
                              excerpt=r.get("excerpt", ""), version=r.get("version"), status=r.get("status"), tool="search_knowledge_base", call_id=call_id))


def scoped_services(services: list[dict[str, Any]], domain: str | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    in_domain = [s for s in services if s.get("domain") == domain] if domain else list(services)
    deps = {d for s in in_domain for d in s.get("dependencies", [])}
    return in_domain, [s for s in services if s["name"] in deps and s not in in_domain]


def concept_internal_support(concept: str, services: list[dict[str, Any]], code: list[dict[str, Any]], domain: str | None = None) -> dict[str, Any]:
    terms = config().get("concept_catalog_terms", {}).get(concept, [])
    in_domain, shared = scoped_services(services, domain)

    def matches(pool):
        return [s for s in pool if any(t in _cap_terms(c) for c in s.get("capabilities", []) for t in terms)]

    in_domain = [s for s in in_domain if not any(c.endswith("_adapter") for c in s.get("capabilities", []))]
    svc = matches(in_domain) or matches(shared)
    roots = [s.get("source_path", "~") for s in in_domain + shared]
    code_terms = [t.split("{")[0] for t in config()["actions"].get(concept, {}).get("code_terms", [])]
    refs = [m for m in code if code_terms and any(m["path"].startswith(r) for r in roots)
            and any(t.lower() in (m.get("matched_term") or "").lower() or t.lower() in (m.get("symbol") or "").lower() for t in code_terms)]
    defs = [m for m in refs if m.get("is_definition") or m.get("symbol_kind") in {"class", "interface", "record", "enum"}]
    defs.sort(key=lambda m: (m.get("symbol_kind") != "class", (m.get("symbol") or "").startswith("I"), len(m.get("symbol") or "")))
    return {"services": svc, "code_refs": refs, "definitions": defs}


def platform_capabilities(services: list[dict[str, Any]], code: list[dict[str, Any]]) -> list[PlatformCapability]:
    out = []
    for s in services:
        root = s.get("source_path", "")
        refs = [m["evidence_id"] for m in code if root and m["path"].startswith(root)]
        out.append(PlatformCapability(service=s["name"], domain=s.get("domain"), description=s.get("description", ""), owner=s.get("owner"),
                                      capabilities=s.get("capabilities", []), interfaces=s.get("interfaces", []), dependencies=s.get("dependencies", []),
                                      lifecycle=s.get("lifecycle"), code_refs=refs[:6], evidence_ids=[f"catalog:{s['name']}"] + refs[:3]))
    return out


def parse_enum_members(snippet: str) -> list[str]:
    members = []
    started = False
    for raw in snippet.splitlines():
        line = re.sub(r"^\s*\d+\s{2}", "", raw)
        if re.search(r"\benum\s+\w+", line):
            started = True
            continue
        if not started:
            continue
        m = re.match(r"^\s*([A-Z][A-Za-z0-9_]*)\s*(=\s*\d+)?\s*,?\s*(//.*)?$", line)
        if m:
            members.append(m.group(1))
        elif "}" in line:
            break
    return members


def find_status_type(interface_snippets: list[str]) -> str | None:
    for snip in interface_snippets:
        m = re.search(r"\b([A-Z]\w*Status)\s+Map\w*\(", snip) or re.search(r"\b([A-Z]\w*Status)\b", snip)
        if m:
            return m.group(1)
    return None


def status_mapping_analysis(vm: VendorModel, internal_members: list[str], nouns: set[str] | None = None) -> dict[str, Any] | None:
    enums = vm.status_enums(nouns)
    if not enums or not internal_members:
        return None
    vendor_values = sorted({v for vals in enums.values() for v in vals})
    doc_states = sorted({m.group(1).lower() for s in vm.sections for m in re.finditer(r"status\s+`?([a-z_]+)`?", s.text) if s.source_type == "vendor_clarification"})
    vendor_values = sorted(set(vendor_values) | {d for d in doc_states if d not in {"code", "of", "is"}})
    internal_lower = {m.lower(): m for m in internal_members}
    direct = {v: internal_lower[v] for v in vendor_values if v in internal_lower}
    unmapped = [v for v in vendor_values if v not in internal_lower]
    return {"vendor_statuses": vendor_values, "internal_statuses": internal_members, "direct_matches": direct, "needs_mapping": unmapped,
            "evidence_ids": [vm.schemas[n.split(".")[0]]["evidence_id"] for n in enums if n.split(".")[0] in vm.schemas]}


def component_decisions(*, domain: str | None, vendor: VendorModel, services: list[dict[str, Any]], code: list[dict[str, Any]],
                        similar: list[dict[str, Any]], concept_results: dict[str, dict[str, Any]], requirement_concepts: set[str],
                        status_mapping: dict[str, Any] | None, unresolved: list[dict[str, Any]], vendor_flows: set[str]) -> list[ComponentDecision]:
    decisions: list[ComponentDecision] = []
    vname = vendor.name or "Vendor"
    in_domain = [s for s in services if s.get("domain") == domain]
    adapters = [s for s in in_domain if any(c.endswith("_adapter") for c in s.get("capabilities", []))]
    cores = [s for s in in_domain if s not in adapters and any(i.endswith("Provider") for i in s.get("interfaces", []))]
    provider_ifaces = [i for s in cores for i in s.get("interfaces", []) if i.endswith("Provider")]
    iface_defs = [m for m in code if m.get("is_definition") and m.get("symbol") in provider_ifaces]

    # 1) Core domain orchestration service(s)
    for core in cores:
        changes, eids = [], [f"catalog:{core['name']}"] + [m["evidence_id"] for m in code if m["path"].startswith(core.get("source_path", "~"))][:3]
        if status_mapping and status_mapping["needs_mapping"]:
            changes.append(f"Map {vname} statuses {', '.join(status_mapping['needs_mapping'])} onto the internal state machine "
                           f"({', '.join(status_mapping['internal_statuses'])}); direct matches: {', '.join(status_mapping['direct_matches']) or 'none'}")
            eids += status_mapping["evidence_ids"]
        polling_adapters = [a for a in adapters if any("polling" in c for c in a.get("capabilities", []))]
        vendor_pushes = bool(vendor.webhooks) or any(re.search(r"webhook|subscription", op["path"], re.I) for op in vendor.all_ops())
        if polling_adapters and vendor_pushes and requirement_concepts & {"receive_events", "changes", "sync"}:
            changes.append(f"Add an event-driven inbound path: existing {', '.join(a['name'] for a in polling_adapters)} relies on polling, {vname} pushes events")
            eids += [f"catalog:{a['name']}" for a in polling_adapters]
        unsupported = [c for c, r in concept_results.items() if r["status"] in {"not_documented", "explicit_unsupported"} and c in {"cancel", "dedupe"}]
        if unsupported and "cancel" in unsupported:
            changes.append("Ensure the adapter's declared capabilities drive graceful degradation for unconfirmed operations (e.g. cancellation)")
        action = "EXTEND" if changes else "REUSE"
        decisions.append(ComponentDecision(
            key=f"svc:{core['name']}", name=f"{core['name']} ({', '.join(provider_ifaces) or 'orchestration'})", existing=True,
            current_responsibility=core.get("description", ""), action=action, required_changes=changes or ["None — use as-is through the provider interface"],
            dependencies=core.get("dependencies", []), evidence_ids=list(dict.fromkeys(eids)),
            rationale=("Owns the provider abstraction that new vendors plug into" + ("; needs vendor-specific mapping" if changes else "; no changes required"))))

    # 2) New vendor adapter (BUILD), patterned on similar integrations
    if provider_ifaces:
        pattern = [r for s in similar for r in s.get("implementation_references", [])]
        eids = [m["evidence_id"] for m in iface_defs] + [r["evidence_id"] for r in pattern]
        sim_ev = [e["evidence_id"] for s in similar for e in s.get("evidence", [])][:2]
        decisions.append(ComponentDecision(
            key="new:adapter", name=f"{vname} adapter (implements {provider_ifaces[0]})", existing=False, proposal=True,
            current_responsibility="—", action="BUILD",
            required_changes=[f"Implement {provider_ifaces[0]} for {vname}: request/response mapping, error translation, token client",
                              *( [f"Follow the structure of {', '.join(r['service'] for r in pattern)}"] if pattern else [])],
            dependencies=[c["name"] for c in cores] + ["identity-service"], evidence_ids=list(dict.fromkeys(eids + sim_ev)),
            open_questions=[f"{u['title']}" for u in unresolved][:3],
            rationale="No adapter exists for this vendor; the documented adapter pattern requires one per vendor"))

    # 3) Webhook/event handler
    vendor_pushes = bool(vendor.webhooks) or any(re.search(r"webhook|subscription", op["path"], re.I) for op in vendor.all_ops())
    if vendor_pushes and requirement_concepts & {"notify", "receive_events", "read", "changes", "sync"}:
        pattern_svcs = [s for s in services if any("webhook" in c for c in s.get("capabilities", []))]
        hdrs = sorted({h for w in vendor.webhooks for h in w.get("headers", [])})
        wh_eids = [w["evidence_id"] for w in vendor.webhooks] + [op["evidence_id"] for op in vendor.all_ops() if re.search(r"webhook|subscription", op["path"])]
        changes = ["Verify signatures" + (f" ({', '.join(hdrs)})" if hdrs else ""), "Deduplicate by event id", "Tolerate out-of-order delivery through the domain state machine",
                   "Resolve tenant before processing"]
        decisions.append(ComponentDecision(
            key="new:webhook-handler", name=f"{vname} webhook handler", existing=False, proposal=True, action="BUILD",
            required_changes=changes, dependencies=[c["name"] for c in cores],
            evidence_ids=list(dict.fromkeys(wh_eids + [f"catalog:{s['name']}" for s in pattern_svcs])),
            open_questions=[u["title"] for u in unresolved if u["topic"] in {"webhook_retries", "tenant_isolation"}],
            rationale="Vendor pushes events; " + (f"reuse the pattern from {', '.join(s['name'] for s in pattern_svcs)}" if pattern_svcs else "no existing handler pattern found")))

    # 4) Shared services the core depends on
    dep_names = {d for c in cores for d in c.get("dependencies", [])}
    for s in services:
        if s["name"] not in dep_names:
            continue
        caps = [_cap_terms(c) for c in s.get("capabilities", [])]
        relevant, changes, why = False, [], ""
        if any("credential" in c or "identity" in c for c in caps):
            relevant = True
            flow_terms = {"clientCredentials": "oauth client credentials", "authorizationCode": "oauth authorization code"}
            missing_flows = [f for f in vendor_flows if flow_terms.get(f) and flow_terms[f] not in caps]
            if missing_flows:
                changes.append(f"Add support for {', '.join(missing_flows)} credentials")
            why = "Stores tenant-scoped vendor credentials and opaque external references"
        if any("notification" in c for c in caps) and requirement_concepts & {"notify"}:
            relevant, why = True, "Sends customer notifications from domain status events; no vendor-specific change needed"
        if any("customer profiles" in c or "change feed" in c for c in caps) and requirement_concepts & {"sync", "changes", "update", "create"}:
            relevant, why = True, "System of record for customer profiles with a change feed for outbound sync"
        if not relevant:
            continue
        refs = [m["evidence_id"] for m in code if m["path"].startswith(s.get("source_path", "~"))][:3]
        decisions.append(ComponentDecision(
            key=f"svc:{s['name']}", name=s["name"], existing=True, current_responsibility=s.get("description", ""),
            action="EXTEND" if changes else "REUSE", required_changes=changes or ["None"], dependencies=s.get("dependencies", []),
            evidence_ids=[f"catalog:{s['name']}"] + refs, rationale=why))

    # 5) Code-level reusable components discovered by symbol search (e.g. idempotency store)
    for concept in sorted(requirement_concepts & {"dedupe", "tenant_config"}):
        support = concept_internal_support(concept, services, code, domain)
        for d in support["definitions"][:1]:
            decisions.append(ComponentDecision(
                key=f"code:{d['symbol']}", name=f"{d['symbol']} ({d['path'].split('/')[0] if '/' not in d['path'] else d['path'].rsplit('/', 1)[0]})",
                existing=True, current_responsibility=f"{d['symbol_kind']} {d['symbol']} found at {d['path']}:{d['line']}", action="REUSE",
                required_changes=["Keep as the authoritative guard; vendor-side support is additive"] if concept == "dedupe" else ["None"],
                evidence_ids=[d["evidence_id"]], rationale=f"Internal implementation of '{concept}' already exists"))

    # 6) Deprecated adapters in the same domain
    for a in adapters:
        if a.get("lifecycle") == "deprecated":
            decisions.append(ComponentDecision(
                key=f"svc:{a['name']}", name=a["name"], existing=True, current_responsibility=a.get("description", ""), action="INVESTIGATE",
                required_changes=["Confirm whether tenants on this deprecated adapter migrate to the new vendor"],
                evidence_ids=[f"catalog:{a['name']}"], open_questions=["Is the new vendor a replacement for the deprecated integration?"],
                rationale="Deprecated integration in the same domain"))

    # 7) Unresolved vendor capabilities
    for u in unresolved:
        decisions.append(ComponentDecision(
            key=f"vendor:{u['topic']}", name=f"{vname}: {u['label']}", existing=False, current_responsibility="Vendor capability (unconfirmed)",
            action="INVESTIGATE", required_changes=["Obtain written confirmation from the vendor"], evidence_ids=u["evidence_ids"],
            open_questions=[u["question"]], rationale=u["title"]))
    return decisions
