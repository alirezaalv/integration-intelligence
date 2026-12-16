"""Vendor model built from parse_openapi / parse_document results: inventory, concept checks, documentation gaps."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.analysis.evidence import EvidenceRegistry
from app.analysis.lexicon import config, expand_nouns, is_item_path, known_domain_nouns, path_resource
from app.schemas import Evidence, VendorCapability

DOC_ENDPOINT = re.compile(r"`?\b(GET|POST|PUT|PATCH|DELETE)\s+(/[A-Za-z0-9_\-{}/]+)`?")
QUANT = re.compile(r"\b\d+(\.\d+)?\s*(seconds?|minutes?|hours?|days?|business days|weeks?|attempts?|times|requests? per|per second|per minute)", re.I)


@dataclass
class Section:
    evidence_id: str
    document_id: str
    filename: str
    heading: str
    heading_path: list[str]
    text: str
    signals: list[str]
    source_type: str  # vendor_doc | vendor_clarification

    @property
    def full(self) -> str:
        return " ".join(self.heading_path) + "\n" + self.text


@dataclass
class VendorModel:
    operations: list[dict[str, Any]] = field(default_factory=list)
    documented_ops: list[dict[str, Any]] = field(default_factory=list)
    webhooks: list[dict[str, Any]] = field(default_factory=list)
    auth: list[dict[str, Any]] = field(default_factory=list)
    schemas: dict[str, Any] = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    name: str | None = None
    analysed: bool = False

    # ---- lookups ----------------------------------------------------------------------------
    def all_ops(self) -> list[dict[str, Any]]:
        return self.operations + self.documented_ops

    def ops_matching(self, methods: list[str], shape: str | None, nouns: set[str]) -> list[dict[str, Any]]:
        out = []
        for op in self.all_ops():
            if op["method"] not in methods:
                continue
            res = path_resource(op["path"])
            if nouns and res not in nouns:
                continue
            if shape == "collection" and is_item_path(op["path"]):
                continue
            if shape == "item" and not is_item_path(op["path"]):
                continue
            if any(k in op["path"].lower() for k in ("cancel", "void", "refund")) and shape is not None:
                continue
            out.append(op)
        return out

    def sections_with(self, patterns: list[str], source_types: set[str] | None = None) -> list[Section]:
        out = []
        for s in self.sections:
            if source_types and s.source_type not in source_types:
                continue
            if any(re.search(p, s.full, re.I) for p in patterns):
                out.append(s)
        return out

    def resource_nouns(self) -> set[str]:
        return {r for op in self.all_ops() if (r := path_resource(op["path"]))}

    def status_enums(self, nouns: set[str] | None = None) -> dict[str, list[str]]:
        """Status enums of resource schemas (optionally only schemas named after one of `nouns`)."""
        out: dict[str, list[str]] = {}
        for name, schema in self.schemas.items():
            if nouns and not any(n in name.lower() for n in nouns):
                continue
            if "status" in name.lower() and schema.get("enum"):
                out[name] = list(schema["enum"])
            for prop, spec in (schema.get("properties") or {}).items():
                if prop == "status" and spec.get("enum"):
                    out.setdefault(name + ".status", list(spec["enum"]))
        return out


def vendor_name_from(metadata_titles: list[str], doc_titles: list[str]) -> str | None:
    for t in metadata_titles + doc_titles:
        if not t:
            continue
        name = re.sub(r"\b(API|REST|OpenAPI|Specification|Reference)\b", "", t, flags=re.I)
        name = re.split(r"\s+[—\-:]\s+", name)[0].strip(" —-:")
        if name:
            return name
    return None


def build_vendor_model(openapi_results: list[dict[str, Any]], doc_results: list[dict[str, Any]], registry: EvidenceRegistry,
                       doc_kinds: dict[str, str]) -> VendorModel:
    vm = VendorModel()
    titles = []
    for res in openapi_results:
        if not res.get("ok"):
            vm.warnings.append(f"{res.get('filename') or res.get('document_id')}: {res.get('error', {}).get('message')}")
            continue
        vm.analysed = True
        titles.append(res["metadata"].get("title", ""))
        vm.metadata = {**res["metadata"], "warnings": res.get("warnings", [])} if not vm.metadata else vm.metadata
        vm.warnings.extend(res.get("warnings", []))
        registry.add(Evidence(evidence_id=f"openapi:{res['document_id']}#/paths", source_type="vendor_openapi", title=res.get("filename") or "",
                              source_path=res.get("filename"), location="/paths (entire API contract)",
                              excerpt="Operations: " + "; ".join(f"{o['method']} {o['path']}" for o in res["operations"]), tool="parse_openapi"))
        for op in res["operations"]:
            vm.operations.append({**op, "source": "contract"})
            registry.add(Evidence(evidence_id=op["evidence_id"], source_type="vendor_openapi", title=res.get("filename") or "",
                                  source_path=res.get("filename"), location=f"{op['pointer']} (line {op['line']})",
                                  excerpt=f"{op['method']} {op['path']} — {op['summary']}", tool="parse_openapi"))
        for wh in res["webhooks"]:
            vm.webhooks.append({**wh, "source": "contract"})
            registry.add(Evidence(evidence_id=wh["evidence_id"], source_type="vendor_openapi", title=res.get("filename") or "",
                                  source_path=res.get("filename"), location=f"{wh['pointer']} (line {wh['line']})",
                                  excerpt=f"Webhook {wh['name']}: {wh['summary']} {wh['description']}".strip(), tool="parse_openapi"))
        for a in res["auth_methods"]:
            vm.auth.append(a)
            registry.add(Evidence(evidence_id=a["evidence_id"], source_type="vendor_openapi", title=res.get("filename") or "",
                                  source_path=res.get("filename"), location=f"{a['pointer']} (line {a['line']})",
                                  excerpt=f"Security scheme {a['name']}: {a['type']} {', '.join(a['flows'])} scopes={sum((f['scopes'] for f in a['flows'].values()), [])}",
                                  tool="parse_openapi"))
        for name, sch in res["schemas"].items():
            vm.schemas[name] = sch
            registry.add(Evidence(evidence_id=sch["evidence_id"], source_type="vendor_openapi", title=res.get("filename") or "",
                                  source_path=res.get("filename"), location=f"{sch['pointer']} (line {sch.get('line')})",
                                  excerpt=f"Schema {name}: fields {', '.join(list((sch.get('properties') or {}).keys())[:12]) or sch.get('enum')}",
                                  tool="parse_openapi"))
    for res in doc_results:
        if not res.get("ok"):
            vm.warnings.append(f"{res.get('filename') or res.get('document_id')}: {res.get('error', {}).get('message')}")
            continue
        vm.analysed = True
        kind = doc_kinds.get(res["document_id"], "vendor_doc")
        source_type = "vendor_clarification" if kind == "vendor_clarification" else "vendor_doc"
        titles.append(res.get("title", ""))
        for s in res["sections"]:
            sec = Section(evidence_id=s["evidence_id"], document_id=res["document_id"], filename=res.get("filename") or "",
                          heading=s["heading"], heading_path=s["heading_path"], text=s["text"], signals=s.get("signals", []),
                          source_type=source_type)
            vm.sections.append(sec)
            registry.add(Evidence(evidence_id=s["evidence_id"], source_type=source_type, title=res.get("title") or res.get("filename") or "",
                                  source_path=res.get("filename"),
                                  location=" > ".join(s["heading_path"]) + (f" (lines {s['line_start']}-{s['line_end']})" if s.get("line_start") else f" (page {s.get('page')})"),
                                  excerpt=s["text"][:600], tool="parse_document"))
            for m in DOC_ENDPOINT.finditer(s["text"]):
                method, path = m.group(1), m.group(2).rstrip("/")
                if any(op["method"] == method and op["path"] == path for op in vm.operations):
                    continue
                if any(op["method"] == method and op["path"] == path for op in vm.documented_ops):
                    continue
                sentence = _sentence_around(s["text"], m.start())
                vm.documented_ops.append({"operation_id": f"doc_{method.lower()}_{path}", "method": method, "path": path,
                                          "summary": sentence[:200], "description": sentence, "parameters": [], "responses": {},
                                          "evidence_id": s["evidence_id"], "source": "clarification" if source_type == "vendor_clarification" else "documentation"})
    clean_titles = [t for t in titles if t and not re.search(r"business requirements|responses to", t, re.I)]
    vm.name = vendor_name_from([vm.metadata.get("title", "")], clean_titles)
    if vm.name:
        vm.name = re.sub(r"\s+(Payments|CRM)\s+—.*$", r" \1", vm.name)
    return vm


def _sentence_around(text: str, pos: int) -> str:
    start = max(text.rfind(". ", 0, pos), text.rfind("\n", 0, pos)) + 1
    end_candidates = [i for i in (text.find(". ", pos), text.find("\n", pos)) if i != -1]
    end = min(end_candidates) if end_candidates else len(text)
    return text[start:end + 1].strip()


def inventory(vm: VendorModel) -> list[VendorCapability]:
    caps: list[VendorCapability] = []
    for op in vm.all_ops():
        caps.append(VendorCapability(
            key=f"{op['method']} {op['path']}", kind="operation" if op["source"] == "contract" else "documented_operation",
            name=op.get("operation_id") or f"{op['method']} {op['path']}", method=op["method"], path=op["path"], summary=op.get("summary", ""),
            details={"required_headers": op.get("required_headers", []), "responses": sorted((op.get("responses") or {}).keys()),
                     "security": op.get("security", []), "parameters": [p["name"] for p in op.get("parameters", [])]},
            source=op["source"] if op["source"] in {"contract", "documentation", "clarification"} else "contract",
            evidence_ids=[op["evidence_id"]]))
    for wh in vm.webhooks:
        caps.append(VendorCapability(key=f"webhook {wh['name']}", kind="webhook", name=wh["name"], summary=wh.get("summary", ""),
                                     details={"headers": wh.get("headers", [])}, evidence_ids=[wh["evidence_id"]]))
    for a in vm.auth:
        caps.append(VendorCapability(key=f"auth {a['name']}", kind="auth", name=a["name"], summary=f"{a['type']} {', '.join(a['flows'])}",
                                     details={"flows": a["flows"]}, evidence_ids=[a["evidence_id"]]))
    return caps


# ---- documentation completeness checks ---------------------------------------------------------

def _quantified_sections(vm: VendorModel, topic_patterns: list[str]) -> list[Section]:
    return [s for s in vm.sections_with(topic_patterns) if QUANT.search(s.text) and any(
        QUANT.search(sent) for sent in re.split(r"(?<=[.!?])\s+|\n", s.text) if any(re.search(p, sent, re.I) for p in topic_patterns))]


def documentation_checks(vm: VendorModel, requirement_concepts: set[str]) -> list[dict[str, Any]]:
    """Return [{topic, passed, detail, evidence_ids, resolved_by, context}] for applicable checks."""
    results: list[dict[str, Any]] = []
    spec_eids = [op["evidence_id"] for op in vm.operations]

    # Webhook retry contract
    has_events = bool(vm.webhooks) or any(re.search(r"webhook|subscription", op["path"], re.I) for op in vm.all_ops())
    if has_events:
        retry_secs = vm.sections_with([r"retr(y|ies|ied)", r"redeliver", r"re-deliver"])
        quantified = _quantified_sections(vm, [r"retr(y|ies|ied)", r"redeliver", r"attempt"])
        vague = [s for s in retry_secs if "vague_language" in s.signals]
        detail = ("Retry behaviour is described only vaguely" + (f" (\"{_quote(vague[0].text, r'redeliver|retr')}\")" if vague else "")
                  if retry_secs else "No retry or redelivery behaviour is documented for webhooks")
        results.append({"topic": "webhook_retries", "passed": bool(quantified), "detail": detail,
                        "evidence_ids": [s.evidence_id for s in retry_secs] or [w["evidence_id"] for w in vm.webhooks],
                        "resolved_by": [s.evidence_id for s in quantified], "context": {}})

    # Rate limits
    rl_signal = vm.metadata.get("rate_limit_signals", {}).get("documents_429") or bool(vm.sections_with([r"rate.?limit"]))
    if rl_signal or vm.operations:
        quantified = _quantified_sections(vm, [r"rate.?limit", r"requests? per", r"per second", r"per minute", r"\brps\b"])
        mentions = vm.sections_with([r"rate.?limit", r"429"])
        desc = vm.metadata.get("description", "")
        detail = ("429 responses are documented but no numeric limits are given" if rl_signal else "No rate limits are documented")
        if re.search(r"may be rate limited", desc, re.I):
            detail += " (API description: \"Requests may be rate limited\")"
        results.append({"topic": "rate_limits", "passed": bool(quantified), "detail": detail,
                        "evidence_ids": [s.evidence_id for s in mentions] + [op["evidence_id"] for op in vm.operations if "429" in (op.get("responses") or {})][:3],
                        "resolved_by": [s.evidence_id for s in quantified], "context": {}})

    # Certification turnaround
    cert = vm.sections_with([r"certif"])
    if cert:
        quantified = [s for s in cert if any(
            re.search(r"\b\d+\s*(business days|days|weeks?)\b", sent, re.I) and re.search(r"certif|review|turnaround|approv", sent, re.I)
            for sent in re.split(r"(?<=[.!?])\s+|\n", s.text))]
        results.append({"topic": "certification_turnaround", "passed": bool(quantified),
                        "detail": "Certification steps are documented but no turnaround time is given",
                        "evidence_ids": [s.evidence_id for s in cert][:4], "resolved_by": [s.evidence_id for s in quantified], "context": {}})

    # Identifier mapping (customer/external references in request schemas)
    id_fields = []
    for name, schema in vm.schemas.items():
        for prop, spec in (schema.get("properties") or {}).items():
            if re.search(r"(customer|external|partner)_?(ref|reference|id)$|^external_id$", prop):
                if prop == "id":
                    continue
                id_fields.append((name, prop, spec, schema["evidence_id"]))
    if id_fields:
        unclear = [(n, p, s, e) for n, p, s, e in id_fields if not re.search(r"unique", s.get("description", ""), re.I)]
        field_names = sorted({p for _, p, _, _ in unclear})
        resolving = [s for s in vm.sections if any(any(f in sent and re.search(r"unique", sent, re.I) for f in field_names)
                                                   for sent in re.split(r"(?<=[.!?])\s+|\n", s.text))]
        results.append({"topic": "identifier_mapping", "passed": not unclear or bool(resolving),
                        "detail": "Format, length and uniqueness are not specified for " + ", ".join(f"`{f}`" for f in field_names) if unclear else "",
                        "evidence_ids": list(dict.fromkeys(e for _, _, _, e in unclear)), "resolved_by": [s.evidence_id for s in resolving],
                        "context": {"fields": ", ".join(f"`{f}`" for f in field_names)}})

    # Pagination
    list_ops = [op for op in vm.operations if op["method"] == "GET" and not is_item_path(op["path"])]
    ambiguous = []
    for op in list_ops:
        for p in op.get("parameters", []):
            if p["in"] == "query" and p["name"] in {"page", "next", "page_token", "offset"}:
                if not re.search(r"cursor|token|offset|opaque|number", p.get("description", ""), re.I):
                    ambiguous.append((op, p))
    if list_ops:
        params = sorted({p["name"] for _, p in ambiguous})
        resolving = [s for s in vm.sections if any(re.search(rf"`?{pn}`?", s.text) for pn in params) and re.search(r"cursor|opaque", s.text, re.I)] if params else []
        results.append({"topic": "pagination", "passed": not ambiguous or bool(resolving),
                        "detail": "Pagination parameter(s) " + ", ".join(f"`{p}`" for p in params) + " have no documented semantics (cursor vs page number, stability under concurrent writes)" if ambiguous else "",
                        "evidence_ids": list(dict.fromkeys(op["evidence_id"] for op, _ in ambiguous)), "resolved_by": [s.evidence_id for s in resolving],
                        "context": {"params": "/".join(params), "ops": ", ".join(sorted({f"{op['method']} {op['path']}" for op, _ in ambiguous}))}})

    # Bulk operations — only relevant for synchronisation-style requirements
    if requirement_concepts & {"sync"}:
        bulk_ops = [op for op in vm.all_ops() if re.search(r"batch|bulk|import", op["path"], re.I)]
        manual = vm.sections_with([r"csv import", r"dashboard.*import", r"large data"])
        results.append({"topic": "bulk_operations", "passed": bool(bulk_ops),
                        "detail": "No batch/bulk endpoint in the API contract" + ("; documentation only mentions a manual dashboard import" if manual else ""),
                        "evidence_ids": [s.evidence_id for s in manual] + spec_eids[:1], "resolved_by": [op["evidence_id"] for op in bulk_ops],
                        "context": {}})

    # Deletion semantics
    deletes = [op for op in vm.operations if op["method"] == "DELETE"]
    if deletes:
        semantics = re.compile(r"soft|hard|permanent|archiv|purge|restor|recover|retain", re.I)
        unclear = [op for op in deletes if not semantics.search(op.get("description", "") + op.get("summary", ""))]
        resolving = [s for s in vm.sections if re.search(r"delet", s.text, re.I) and semantics.search(s.text)]
        results.append({"topic": "deletion_semantics", "passed": not unclear or bool(resolving),
                        "detail": "Delete operation(s) do not say whether deletion is soft or permanent: " + ", ".join(f"{op['method']} {op['path']}" for op in unclear),
                        "evidence_ids": [op["evidence_id"] for op in unclear] + [s.evidence_id for s in vm.sections_with([r"deleted contacts|delet"])][:1],
                        "resolved_by": [s.evidence_id for s in resolving], "context": {"ops": ", ".join(f"{op['method']} {op['path']}" for op in unclear)}})

    # Token lifecycle and tenant isolation
    if vm.auth or vm.sections_with([r"oauth", r"api key", r"authenticat"]):
        lifecycle = vm.sections_with([r"expire", r"expires_in", r"valid for", r"lifetime"])
        results.append({"topic": "token_lifecycle", "passed": bool(lifecycle), "detail": "Token lifetime / refresh behaviour is not documented",
                        "evidence_ids": [a["evidence_id"] for a in vm.auth], "resolved_by": [s.evidence_id for s in lifecycle], "context": {}})
        tenancy = vm.sections_with([r"multiple (customers|businesses|organi[sz]ations|tenants)", r"on behalf of", r"workspace", r"sub-?account"])
        clear = [s for s in tenancy if "vague_language" not in s.signals]
        vague = [s for s in tenancy if "vague_language" in s.signals]
        results.append({"topic": "tenant_isolation", "passed": bool(clear) and not (vague and not clear),
                        "detail": ("Multi-customer isolation is only described vaguely (\"" + _quote(vague[0].text, r"contact|may") + "\")") if vague and not clear
                        else "The documentation does not describe how to isolate multiple businesses/tenants",
                        "evidence_ids": [s.evidence_id for s in tenancy] or [a["evidence_id"] for a in vm.auth],
                        "resolved_by": [s.evidence_id for s in clear], "context": {}})
    return results


def _quote(text: str, pattern: str) -> str:
    for sent in re.split(r"(?<=[.!?])\s+|\n", text):
        if re.search(pattern, sent, re.I):
            return sent.strip()[:180]
    return text.strip()[:180]


# ---- concept evaluation -------------------------------------------------------------------

def evaluate_concept(vm: VendorModel, concept: str, nouns: set[str], doc_checks: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Return {status, evidence_ids, endpoints, note, missing, gap_topic} for one requirement concept.

    status ∈ supported | partial | not_documented | explicit_unsupported | conflicting | unknown
    """
    spec = config()["actions"].get(concept, {})
    if not vm.analysed:
        return {"status": "unknown", "evidence_ids": [], "endpoints": [], "note": "Vendor documentation could not be analysed", "missing": [], "gap_topic": None}
    expanded = expand_nouns(sorted(nouns))
    # Nouns the vendor exposes constrain matching; unknown vocabulary that matches no vendor resource imposes no constraint,
    # while known domain nouns that the vendor lacks keep it (so "cancel transfers" never matches an unrelated resource).
    resource_nouns = (expanded & vm.resource_nouns()) or (expanded & known_domain_nouns())
    if concept in {"create", "read", "update", "list", "delete"}:
        ops = vm.ops_matching(spec["methods"], spec.get("path_shape"), resource_nouns)
        if not ops and concept == "read":
            ops = vm.ops_matching(["GET"], None, resource_nouns)
        if ops:
            return _ok(ops, f"{', '.join(o['method'] + ' ' + o['path'] for o in ops)} documented")
        return _missing(f"No {concept} operation for {'/'.join(sorted(nouns)) or 'the resource'} in the vendor contract", None)
    if concept == "cancel":
        ops = [op for op in vm.all_ops() if any(k in op["path"].lower() for k in spec["path_keywords"])
               and (not resource_nouns or path_resource(op["path"]) in resource_nouns)]
        limits = [s for s in vm.sections_with([r"cancel"]) if "explicit_limitation" in s.signals and re.search(r"(cannot|not) (be )?cancel", s.text, re.I)
                  and not ops]
        if ops:
            note = f"{', '.join(o['method'] + ' ' + o['path'] for o in ops)} " + ("(from approved vendor clarification)" if any(o["source"] == "clarification" for o in ops) else "documented")
            return _ok(ops, note)
        if limits:
            return {"status": "explicit_unsupported", "evidence_ids": [s.evidence_id for s in limits], "endpoints": [],
                    "note": "Vendor states cancellation is not possible: " + _quote(limits[0].text, r"cancel"), "missing": [], "gap_topic": None}
        statuses = sorted({v for vals in vm.status_enums(resource_nouns).values() for v in vals})
        note = "No cancellation endpoint in the vendor contract" + (f"; status enum ({', '.join(statuses)}) has no cancelled state" if statuses and not any("cancel" in s for s in statuses) else "")
        return _missing(note, "cancellation", [e for e in (_status_schema_eid(vm, resource_nouns),) if e])
    if concept == "dedupe":
        hdr = [op for op in vm.all_ops() if any(re.search(p, h, re.I) for h in op.get("required_headers", []) + [x["name"] for x in op.get("parameters", [])] for p in spec["header_patterns"])]
        text = [s for s in vm.sections_with(spec["text_patterns"]) if not re.search(r"(not|no) (support|idempot)", s.text, re.I)]
        conflict_409 = [op for op in vm.operations if op["method"] in {"POST", "PUT"} and "409" in (op.get("responses") or {})
                        and re.search("|".join(spec["conflict_patterns"]), op["responses"]["409"].get("description", ""), re.I)]
        unique_text = [s for s in vm.sections if re.search(r"\bunique\b", s.text, re.I) and re.search(r"409|duplicate|already exists", s.text, re.I)]
        if hdr or text:
            eids = [o["evidence_id"] for o in hdr] + [s.evidence_id for s in text]
            src = "approved vendor clarification" if any(s.source_type == "vendor_clarification" for s in text) else "vendor documentation"
            return {"status": "supported", "evidence_ids": eids, "endpoints": [f"{o['method']} {o['path']}" for o in hdr],
                    "note": f"Vendor-side idempotency documented ({src})" + (": " + _quote(text[0].text, "idempot") if text else ""), "missing": [], "gap_topic": None}
        if conflict_409 or unique_text:
            eids = [o["evidence_id"] for o in conflict_409] + [s.evidence_id for s in unique_text]
            return {"status": "supported", "evidence_ids": eids, "endpoints": [f"{o['method']} {o['path']} → 409" for o in conflict_409],
                    "note": "Vendor rejects duplicates on a unique field (409 Conflict)", "missing": [], "gap_topic": None}
        creates = [op for op in vm.operations if op["method"] == "POST"]
        return _missing("No idempotency key or duplicate-rejection behaviour documented for " + (", ".join(f"POST {o['path']}" for o in creates) or "create operations"),
                        "idempotency", [o["evidence_id"] for o in creates])
    if concept in {"notify", "receive_events"}:
        events = [w for w in vm.webhooks if not resource_nouns or any(n in w["name"].lower() for n in resource_nouns)] or vm.webhooks
        subs = [op for op in vm.all_ops() if re.search(r"webhook|subscription", op["path"], re.I)]
        if not events and not subs:
            return _missing("No webhooks or event subscriptions documented; status would require polling", "webhook_retries")
        eids = [w["evidence_id"] for w in events] + [o["evidence_id"] for o in subs]
        endpoints = [f"webhook {w['name']}" for w in events] + [f"{o['method']} {o['path']}" for o in subs]
        retry = doc_checks.get("webhook_retries")
        if retry and not retry["passed"]:
            return {"status": "partial", "evidence_ids": eids + retry["evidence_ids"], "endpoints": endpoints,
                    "note": f"Events available ({', '.join(endpoints)}) but retry guarantees are unclear", "missing": ["Webhook retry/redelivery contract"],
                    "gap_topic": "webhook_retries"}
        return _ok_eids(eids, endpoints, f"Events available ({', '.join(endpoints)})")
    if concept == "changes":
        ops = [op for op in vm.all_ops() if op["method"] == "GET" and (
            any(k in op["path"].lower() for k in spec["path_keywords"]) or any(p["name"] in spec["param_keywords"] for p in op.get("parameters", [])))]
        if not ops:
            return _missing("No change feed or 'updated since' query documented", None)
        pag = doc_checks.get("pagination")
        if pag and not pag["passed"] and any(o["evidence_id"] in pag["evidence_ids"] for o in ops):
            return {"status": "partial", "evidence_ids": [o["evidence_id"] for o in ops], "endpoints": [f"{o['method']} {o['path']}" for o in ops],
                    "note": "Change feed exists but its pagination semantics are unclear", "missing": ["Pagination semantics for change feed"],
                    "gap_topic": "pagination"}
        return _ok(ops, "Change feed documented")
    if concept == "sync":
        parts = {c: evaluate_concept(vm, c, nouns, doc_checks) for c in ("create", "update", "changes")}
        statuses = {v["status"] for v in parts.values()}
        eids = [e for v in parts.values() for e in v["evidence_ids"]]
        endpoints = [e for v in parts.values() for e in v["endpoints"]]
        missing = [m for v in parts.values() for m in v["missing"]]
        bulk = doc_checks.get("bulk_operations")
        if bulk and not bulk["passed"]:
            missing.append("Bulk/batch API for initial load and large updates")
        if statuses == {"supported"} and not missing:
            return _ok_eids(eids, endpoints, "Create, update and change retrieval documented")
        if "supported" in statuses or "partial" in statuses:
            return {"status": "partial", "evidence_ids": eids, "endpoints": endpoints,
                    "note": "Core contact operations documented; " + "; ".join(missing or ["some sync operations missing"]), "missing": missing,
                    "gap_topic": "bulk_operations" if bulk and not bulk["passed"] else None}
        return _missing("No synchronisation operations documented", None)
    if concept == "multi_institution":
        hits = []
        for op in vm.all_ops():
            if any(any(k in p["name"].lower() for k in spec["field_keywords"]) for p in op.get("parameters", [])):
                hits.append(op["evidence_id"])
        for sch in vm.schemas.values():
            if any(any(k in prop for k in spec["field_keywords"]) for prop in (sch.get("properties") or {})):
                hits.append(sch["evidence_id"])
        text = vm.sections_with([r"institution", r"\bbanks?\b"])
        desc = vm.metadata.get("description", "")
        if hits:
            return _ok_eids(list(dict.fromkeys(hits))[:4] + [s.evidence_id for s in text][:1], [], "Institution identifiers in the contract (institution_id filters/fields)" +
                            (" and multi-institution support described" if re.search(r"institution", desc, re.I) else ""))
        return _missing("No institution concept in the vendor contract", None)
    if concept == "tenant_config":
        check = doc_checks.get("tenant_isolation")
        eids = check["evidence_ids"] if check else []
        flows = {f for a in vm.auth for f in a["flows"]}
        if check and check["passed"]:
            return _ok_eids(check["resolved_by"] + eids, [], "Per-tenant (workspace/account) credentials are documented" + (" — OAuth authorization code per workspace" if "authorizationCode" in flows else ""))
        if check:
            return {"status": "partial", "evidence_ids": eids, "endpoints": [], "note": check["detail"], "missing": ["Tenant isolation model at the vendor"],
                    "gap_topic": "tenant_isolation"}
        return _missing("Tenant model not documented", "tenant_isolation")
    return _missing(f"No rule to evaluate concept '{concept}'", None)


def _status_schema_eid(vm: VendorModel, nouns: set[str] | None = None) -> str | None:
    for name, sch in vm.schemas.items():
        if nouns and not any(n in name.lower() for n in nouns):
            continue
        if "status" in name.lower() and sch.get("enum"):
            return sch["evidence_id"]
    return None


def _ok(ops: list[dict[str, Any]], note: str) -> dict[str, Any]:
    return {"status": "supported", "evidence_ids": [o["evidence_id"] for o in ops], "endpoints": [f"{o['method']} {o['path']}" for o in ops],
            "note": note, "missing": [], "gap_topic": None}


def _ok_eids(eids: list[str], endpoints: list[str], note: str) -> dict[str, Any]:
    return {"status": "supported", "evidence_ids": list(dict.fromkeys(eids)), "endpoints": endpoints, "note": note, "missing": [], "gap_topic": None}


def _missing(note: str, gap_topic: str | None, eids: list[str] | None = None) -> dict[str, Any]:
    return {"status": "not_documented", "evidence_ids": eids or [], "endpoints": [], "note": note, "missing": [note], "gap_topic": gap_topic}


def without_clarifications(vm: VendorModel) -> VendorModel:
    """Baseline view of the vendor documentation before any human-provided clarification."""
    return VendorModel(operations=vm.operations, documented_ops=[o for o in vm.documented_ops if o["source"] != "clarification"],
                       webhooks=vm.webhooks, auth=vm.auth, schemas=vm.schemas,
                       sections=[s for s in vm.sections if s.source_type != "vendor_clarification"], metadata=vm.metadata,
                       warnings=vm.warnings, name=vm.name, analysed=vm.analysed)
