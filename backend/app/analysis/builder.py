"""Assemble the full assessment from investigation context (tool results). Pure function: same inputs → same output."""

from __future__ import annotations

import re
from typing import Any

from app.analysis import planning
from app.analysis.diagrams import build_architecture, validate_mermaid
from app.analysis.evidence import EvidenceRegistry
from app.analysis.lexicon import config
from app.analysis.platform import (
    component_decisions,
    concept_internal_support,
    find_status_type,
    parse_enum_members,
    platform_capabilities,
    register_catalog,
    register_code,
    register_kb,
    status_mapping_analysis,
)
from app.analysis.requirements import timeline_weeks
from app.analysis.risks import build_gaps, build_questions, build_risks, clarification_contract_drift, detect_conflicts
from app.analysis.scoring import coverage, effective_classification, readiness
from app.analysis.vendor import build_vendor_model, documentation_checks, evaluate_concept, inventory, without_clarifications
from app.schemas import Assessment, CapabilityMapping, Evidence, HumanReview, Requirement, RunInfo, Verification

CONCEPT_LABEL = {"create": "creation", "read": "status retrieval", "update": "updates", "list": "listing", "delete": "deletion", "cancel": "cancellation",
                 "dedupe": "duplicate prevention", "notify": "completion events", "receive_events": "event notifications", "sync": "synchronisation",
                 "changes": "change retrieval", "multi_institution": "multiple institutions", "tenant_config": "tenant configuration"}


def requirement_key(text: str) -> str:
    return "req:" + re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def combine(statuses: list[str], mitigated: bool) -> str:
    s = set(statuses)
    if not s or s == {"unknown"}:
        return "UNKNOWN"
    if "conflicting" in s:
        return "CONFLICTING_EVIDENCE"
    if "explicit_unsupported" in s:
        return "EXPLICITLY_UNSUPPORTED"
    if s == {"supported"}:
        return "SUPPORTED"
    if s & {"supported", "partial"}:
        return "PARTIALLY_SUPPORTED"
    if mitigated:
        return "PARTIALLY_SUPPORTED"
    return "NOT_DOCUMENTED"


def analysis_draft(ctx: dict[str, Any]) -> dict[str, Any]:
    """Lightweight pass used by the agent between iterations to decide follow-up investigation."""
    registry = EvidenceRegistry()
    vm = build_vendor_model(ctx.get("openapi_results", []), ctx.get("doc_results", []), registry, ctx.get("doc_kinds", {}))
    reqs: list[Requirement] = ctx.get("requirements", [])
    concepts = {c for r in reqs for c in r.concepts}
    checks = {c["topic"]: c for c in documentation_checks(vm, concepts)}
    gap_topics = {t for t, c in checks.items() if not c["passed"]}
    missing_concepts = []
    for r in reqs:
        for c in r.concepts:
            res = evaluate_concept(vm, c, set(r.objects), checks)
            if res["gap_topic"] and res["status"] != "supported":
                gap_topics.add(res["gap_topic"])
            if res["status"] in {"not_documented", "unknown"}:
                missing_concepts.append(c)
    iface_snips = [m["snippet"] for m in ctx.get("code_matches", []) if m.get("is_definition") and (m.get("symbol") or "").endswith("Provider")]
    nouns = sorted({o for r in reqs for o in r.objects})
    status_type = None
    if vm.status_enums(set(nouns)) and ctx.get("code_matches"):
        status_type = find_status_type(iface_snips) or (nouns[0].capitalize() + "Status" if nouns else None)
    return {"vendor_name": vm.name, "gap_topics": sorted(gap_topics), "status_type": status_type,
            "missing_concepts": sorted(set(missing_concepts)), "vendor_analysed": vm.analysed, "auth_flows": sorted({f for a in vm.auth for f in a["flows"]})}


def build_assessment(ctx: dict[str, Any]) -> Assessment:
    registry = EvidenceRegistry()
    reqs: list[Requirement] = ctx.get("requirements", [])
    for r in reqs:
        for eid in r.evidence_ids:
            registry.add(Evidence(evidence_id=eid, source_type="requirement", title=r.source.replace("document:", ""), excerpt=r.text,
                                  location=eid.split("#")[-1]))
    vm = build_vendor_model(ctx.get("openapi_results", []), ctx.get("doc_results", []), registry, ctx.get("doc_kinds", {}))
    vendor = vm.name or "the vendor"
    services = ctx.get("catalog_services", [])
    register_catalog(services, registry)
    code = ctx.get("code_matches", [])
    register_code(code, registry)
    kb_all = ctx.get("kb_results_flat", [])
    register_kb(kb_all, registry)
    for s in ctx.get("similar", []):
        register_kb(s.get("evidence", []), registry)
    concepts = {c for r in reqs for c in r.concepts}
    checks_list = documentation_checks(vm, concepts)
    checks = {c["topic"]: c for c in checks_list}
    base_vm = without_clarifications(vm)
    has_clarifications = len(base_vm.sections) != len(vm.sections) or len(base_vm.documented_ops) != len(vm.documented_ops)
    base_checks = {c["topic"]: c for c in documentation_checks(base_vm, concepts)} if has_clarifications else checks
    # A documentation check only becomes a gap if it failed on the vendor's own documentation.
    gap_checks = [c for c in checks_list if not base_checks.get(c["topic"], c)["passed"]]

    # ---- capability mapping -------------------------------------------------------------------
    mapping: list[CapabilityMapping] = []
    concept_gaps: list[dict[str, Any]] = []
    concept_results_all: dict[str, dict[str, Any]] = {}
    for r in reqs:
        statuses, eids, endpoints, missing, notes, internal_bits, code_refs, results = [], [], [], [], [], [], [], {}
        mitigated = False
        for c in r.concepts:
            res = evaluate_concept(vm, c, set(r.objects), checks)
            results[c] = res["status"]
            concept_results_all[c] = res
            statuses.append(res["status"])
            eids += res["evidence_ids"]
            endpoints += res["endpoints"]
            missing += res["missing"]
            notes.append(res["note"])
            if res["gap_topic"] and res["status"] != "supported":
                concept_gaps.append({"topic": res["gap_topic"], "detail": res["note"], "requirements": [r.id], "evidence_ids": res["evidence_ids"]})
            elif has_clarifications:
                base = evaluate_concept(base_vm, c, set(r.objects), base_checks)
                if base["gap_topic"] and base["status"] != "supported":
                    concept_gaps.append({"topic": base["gap_topic"], "detail": base["note"], "requirements": [r.id],
                                         "evidence_ids": base["evidence_ids"], "resolved_by": res["evidence_ids"]})
            support = concept_internal_support(c, services, code, ctx.get("domain"))
            for s in support["services"]:
                caps = [cap for cap in s["capabilities"] if any(t in cap.replace("_", " ") for t in config().get("concept_catalog_terms", {}).get(c, []))]
                internal_bits.append(f"{s['name']} ({', '.join(caps)})")
                eids.append(f"catalog:{s['name']}")
            code_refs += [m["evidence_id"] for m in (support["definitions"] or support["code_refs"])[:2]]
            if support["services"] or support["definitions"]:
                if config()["actions"].get(c, {}).get("internal_mitigation") and res["status"] == "not_documented":
                    mitigated = True
        cls = combine(statuses, mitigated)
        kb_refs = [k["evidence_id"] for t in [g for g in {res.get("gap_topic") for res in [concept_results_all[c] for c in r.concepts]} if g]
                   for k in ctx.get("kb_by_topic", {}).get(t, [])[:2]]
        action = {
            "SUPPORTED": f"Implement in the {vendor} adapter" + (f" using {', '.join(endpoints[:3])}" if endpoints else ""),
            "PARTIALLY_SUPPORTED": "Implement with mitigation; confirm open points with the vendor",
            "NOT_DOCUMENTED": "Ask the vendor; keep out of committed scope until confirmed",
            "EXPLICITLY_UNSUPPORTED": "Product decision required: descope or find an alternative",
            "UNKNOWN": "Provide vendor documentation for this capability",
            "CONFLICTING_EVIDENCE": "Resolve the conflicting sources with the vendor",
        }[cls]
        if cls == "PARTIALLY_SUPPORTED" and mitigated:
            action = "Rely on the existing internal capability; confirm vendor-side behaviour"
        mapping.append(CapabilityMapping(
            requirement_id=r.id, requirement=r.text, priority=r.priority, classification=cls,
            existing_capability="; ".join(dict.fromkeys(internal_bits)) or "No matching internal capability found",
            vendor_capability="; ".join(n for n in notes if n), endpoints=list(dict.fromkeys(endpoints)),
            code_refs=registry.filter_known(code_refs), knowledge_refs=registry.filter_known(kb_refs),
            evidence_ids=registry.filter_known(list(dict.fromkeys(r.evidence_ids + eids))),
            missing_information=list(dict.fromkeys(missing)), recommended_action=action,
            rationale=f"Concept results: {', '.join(f'{CONCEPT_LABEL.get(k, k)}={v}' for k, v in results.items())}"
                      + ("; internal capability mitigates the vendor gap" if mitigated else ""),
            concept_results=results))

    # ---- gaps, conflicts, risks, questions -------------------------------------------------------
    gaps = build_gaps(gap_checks, concept_gaps)
    for g in gaps:
        g.knowledge_refs = [k["evidence_id"] for k in ctx.get("kb_by_topic", {}).get(g.topic, [])[:3]]
        g.evidence_ids = registry.filter_known(g.evidence_ids)
    kb_lookup = {r["document_id"]: r for r in kb_all if not r.get("deprecated")}
    conflicts = detect_conflicts(kb_all, kb_lookup)
    weeks = timeline_weeks(ctx.get("constraints", []))
    nouns = sorted({o for r in reqs for o in r.objects})
    question_ctx = {t: c.get("context", {}) for t, c in checks.items()}
    question_ctx["_global"] = {"object": nouns[0] + "s" if nouns else "records",
                               "create_ops": ", ".join(f"POST {op['path']}" for op in vm.operations if op["method"] == "POST") or "create operations"}
    questions = build_questions(gaps, vendor, question_ctx, mapping)

    # ---- platform components --------------------------------------------------------------------
    enum_members = []
    for m in code:
        if re.search(r"\benum\s+\w*Status\b", m["snippet"]):
            enum_members = parse_enum_members(m["snippet"]) or enum_members
    smap = status_mapping_analysis(vm, enum_members, set(nouns))
    unresolved_vendor = []
    for g in gaps:
        if g.resolved or g.topic not in {"cancellation", "idempotency"}:
            continue
        q = next((q for q in questions if q.topic == g.topic), None)
        unresolved_vendor.append({"topic": g.topic, "label": {"cancellation": "cancellation endpoint", "idempotency": "idempotency support"}[g.topic],
                                  "title": g.title, "evidence_ids": g.evidence_ids, "question": q.question if q else g.detail})
    flows = {f for a in vm.auth for f in a["flows"]}
    decisions = component_decisions(domain=ctx.get("domain"), vendor=vm, services=services, code=code, similar=ctx.get("similar", []),
                                    concept_results=concept_results_all, requirement_concepts=concepts, status_mapping=smap,
                                    unresolved=unresolved_vendor, vendor_flows=flows)
    for d in decisions:
        d.evidence_ids = registry.filter_known(d.evidence_ids)
    identity = next((d for d in decisions if "identity" in d.key), None)
    auth = planning.auth_assessment(vm, checks, identity, ctx.get("kb_by_topic", {}).get("auth", []))
    auth.evidence_ids = registry.filter_known(auth.evidence_ids)
    risks = build_risks(gaps, ctx.get("kb_by_topic", {}), mapping, weeks, conflicts, auth.security_review_reasons)
    drift = clarification_contract_drift(vm)
    if drift:
        from app.schemas import Risk

        risks.append(Risk(id=f"RISK-{len(risks) + 1}", title="Vendor contract does not include clarified endpoints",
                          description="Endpoints confirmed in the clarification are missing from the OpenAPI contract: " + ", ".join(d["endpoint"] for d in drift),
                          severity="low", category="contract", mitigation="Ask the vendor to publish an updated OpenAPI contract before certification.",
                          evidence_ids=[d["evidence_id"] for d in drift], source="contract_drift"))
    for r in risks:
        r.evidence_ids = registry.filter_known(r.evidence_ids)

    # ---- human review -------------------------------------------------------------------------
    apply_reviews(ctx.get("reviews", []), mapping, decisions, risks)
    risk_by_topic = {r.source: r for r in risks}
    for q in questions:
        rr = risk_by_topic.get(f"gap:{q.topic}")
        if rr and rr.status == "resolved" and q.status == "open" and rr.review:
            q.status = "answered"

    cov = coverage(mapping)
    crit = [f"{d.name}" for d in decisions if d.action == "INVESTIGATE" and d.key.startswith("vendor:")
            and any(m.priority == "must" and effective_classification(m) == "EXPLICITLY_UNSUPPORTED" for m in mapping)]
    auth_known = vm.analysed and (bool(vm.auth) or bool(vm.sections_with([r"oauth", r"api key", r"bearer", r"authenticat"])))
    ready = readiness(mapping, risks, auth_known=auth_known, critical_dependencies=crit)
    topics = [t for s in services for t in s.get("publishes", []) if s.get("domain") == ctx.get("domain")]
    arch = build_architecture(decisions, services, vendor, topics)
    diagram_problems = {k: validate_mermaid(v) for k, v in arch.diagrams.items()}
    opts = planning.options(mapping, decisions, vendor)
    kb_rollout = ctx.get("kb_by_topic", {}).get("planning", [])
    plan = planning.plan(mapping, decisions, questions, risks, [k["evidence_id"] for k in kb_rollout], vendor)
    tests = planning.testing_strategy(mapping, gaps, vm, concepts)
    rollout = planning.rollout(kb_rollout)
    metrics = planning.success_metrics(ctx.get("success_criteria", []), concepts)

    reuse = [d.name for d in decisions if d.action == "REUSE"]
    extend = [d.name for d in decisions if d.action == "EXTEND"]
    build = [d.name for d in decisions if d.action == "BUILD"]
    blockers = [f"{m.requirement_id} {m.requirement} ({effective_classification(m).replace('_', ' ').lower()})" for m in mapping
                if m.priority == "must" and effective_classification(m) not in {"SUPPORTED", "PARTIALLY_SUPPORTED"}]
    recommended = next((o for o in opts if o.recommended), opts[0] if opts else None)
    label = ctx.get("domain_label") or ""
    title = vendor if label.lower() in vendor.lower() else f"{vendor} {label}".strip()
    summary = (f"{title}: {len(reqs)} requirements found ({sum(1 for r in reqs if r.priority == 'must')} must-have). "
               f"The vendor documents {cov.score:.0%} of them, weighted by priority. Readiness: {ready.state}. "
               f"Reuse {len(reuse)} existing component(s), extend {len(extend)}, build {len(build)} new. "
               + (f"Must-haves still unclear: {'; '.join(blockers)}." if blockers else "Every must-have has vendor evidence."))
    urgent = [q for q in questions if q.status == "open" and q.priority == "P1"]
    next_actions = []
    if urgent:
        topics = ", ".join(dict.fromkeys(q.topic.replace("_", " ") for q in urgent))
        next_actions.append(f"Send {vendor} the {len(urgent)} high-priority question(s) about {topics}")
    if auth.security_review_required:
        next_actions.append("Book a security review: " + "; ".join(auth.security_review_reasons))
    if recommended:
        next_actions.append(f"Decide implementation option: {recommended.title}")

    # Verification results from validate_evidence (reference validity and semantic support are separate).
    validation = ctx.get("validation") or {}
    for m in mapping:
        v = validation.get("claims", {}).get(f"map:{m.requirement_id}")
        if v:
            m.verification = Verification(reference_validity=v["reference_validity"], semantic_support=v["semantic_support"],
                                          support_score=v.get("support_score"), issues=v.get("issues", []))
    for d in decisions:
        v = validation.get("claims", {}).get(f"comp:{d.key}")
        if v:
            d.verification = Verification(reference_validity=v["reference_validity"], semantic_support=v["semantic_support"],
                                          support_score=v.get("support_score"), issues=v.get("issues", []))
    for eid, ok in (validation.get("evidence_valid") or {}).items():
        if eid in registry.items:
            registry.items[eid].reference_valid = ok

    return Assessment(
        run=RunInfo(**ctx.get("run_info", {"analysis_mode": "deterministic", "status": "complete"})),
        intent=ctx.get("intent", "new_integration"), intent_explanation=ctx.get("intent_explanation", ""),
        domain=ctx.get("domain"), vendor_name=vm.name, executive_summary=summary,
        recommended_approach=(f"{recommended.title}: {recommended.description}" if recommended else ""),
        business_objectives=ctx.get("objectives", []), requirements=reqs, constraints=ctx.get("constraints", []),
        assumptions=["Vendor behaviour not covered by documentation is treated as unknown, never as unsupported.",
                     "Proposed components are recommendations for engineering review, not existing code.",
                     "The internal codebase was inspected read-only; no code was executed."],
        success_criteria=ctx.get("success_criteria", []),
        vendor_capabilities=inventory(vm), api_metadata={**vm.metadata, "parsing_warnings": vm.warnings},
        platform_capabilities=platform_capabilities(services, code), capability_mapping=mapping, component_decisions=decisions,
        architecture=arch, dependencies=[{"component": d.name, "depends_on": d.dependencies, "action": d.action} for d in decisions if d.dependencies],
        authentication=auth, risks=risks, missing_information=gaps, vendor_questions=questions, conflicts=conflicts,
        implementation_options=opts, tradeoff_dimensions=planning.TRADEOFF_DIMENSIONS, implementation_plan=plan, testing_strategy=tests,
        rollout_strategy=rollout, success_metrics=metrics, coverage=cov, readiness=ready, next_actions=next_actions,
        evidence=registry.items,
        validation={**{k: v for k, v in validation.items() if k not in {"claims", "evidence_valid"}},
                    "diagram_problems": {k: v for k, v in diagram_problems.items() if v}, "status_mapping": smap},
    )


def apply_reviews(reviews: list[dict[str, Any]], mapping, decisions, risks) -> None:
    latest: dict[str, dict[str, Any]] = {}
    for r in sorted(reviews, key=lambda r: r["created_at"]):
        latest[r["finding_key"]] = r
    by_req = {requirement_key(m.requirement): m for m in mapping}
    for key, r in latest.items():
        review = HumanReview(action=r["action"], comment=r.get("comment", ""), value=r.get("value"), reviewed_at=r["created_at"])
        if key in by_req:
            m = by_req[key]
            if r["action"] == "override" and r.get("value", {}).get("classification"):
                m.ai_classification = m.classification
                review.superseded_ai_value = m.classification
                m.classification = r["value"]["classification"]
            elif r["action"] == "approve" and r.get("value", {}).get("classification") and r["value"]["classification"] != m.classification:
                review.superseded_ai_value = r["value"]["classification"]  # approved value differs from the new AI result
            m.review = review
            continue
        d = next((d for d in decisions if d.key == key), None)
        if d:
            if r["action"] == "override" and r.get("value", {}).get("action"):
                d.ai_action = d.action
                review.superseded_ai_value = d.action
                d.action = r["value"]["action"]
            d.review = review
            continue
        rk = next((x for x in risks if x.source == key or x.id == key), None)
        if rk:
            if r["action"] == "resolve":
                rk.status = "resolved"
            elif r["action"] == "reopen":
                rk.status = "open"
            rk.review = review
