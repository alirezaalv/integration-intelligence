"""Gaps → risks, vendor questions and conflicts."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.lexicon import config
from app.schemas import CapabilityMapping, Conflict, Gap, Risk, VendorQuestion

MITIGATIONS = {
    "idempotency": "Keep Harbor-side idempotency as the authoritative guard; never auto-retry create calls after timeouts — reconcile by status lookup until vendor idempotency is confirmed.",
    "cancellation": "Declare the operation as unsupported in the adapter until confirmed; return a clear error and hide the action in the UI.",
    "webhook_retries": "Run a reconciliation job that polls non-terminal records; deduplicate events by id.",
    "rate_limits": "Apply a conservative client-side rate limiter and honour Retry-After; load-test against the sandbox.",
    "certification_turnaround": "Start certification early; treat turnaround as a launch-date dependency.",
    "identifier_mapping": "Send opaque per-tenant references from the identity service; never send internal customer ids.",
    "pagination": "Use overlap windows and idempotent upserts when iterating; confirm cursor semantics.",
    "bulk_operations": "Throttle per-record initial loads; confirm batch API before large tenants onboard.",
    "deletion_semantics": "Unlink external references on deletion and confirm vendor retention/purge behaviour.",
    "tenant_isolation": "Use separate credentials per tenant; require security review before onboarding multiple tenants.",
    "token_lifecycle": "Refresh tokens proactively and handle 401 with a single re-authentication.",
    "status_model": "Map unknown statuses to a safe non-terminal state and alert.",
}
CATEGORY = {"idempotency": "reliability", "cancellation": "scope", "webhook_retries": "reliability", "rate_limits": "reliability",
            "certification_turnaround": "schedule", "identifier_mapping": "data", "pagination": "data", "bulk_operations": "scalability",
            "deletion_semantics": "compliance", "tenant_isolation": "security", "token_lifecycle": "security", "status_model": "data"}


def build_gaps(doc_checks: list[dict[str, Any]], concept_gaps: list[dict[str, Any]]) -> list[Gap]:
    cfg = config()["gap_checks"]
    gaps: dict[str, Gap] = {}
    for c in concept_gaps:
        topic = c["topic"]
        spec = cfg.get(topic, {})
        g = gaps.get(topic)
        if g is None:
            gaps[topic] = Gap(id="", topic=topic, title=spec.get("title", topic), detail=c["detail"], severity=spec.get("severity", "medium"),
                              related_requirements=list(c.get("requirements", [])), evidence_ids=list(c.get("evidence_ids", [])),
                              resolved=bool(c.get("resolved_by")), resolved_by=list(c.get("resolved_by", [])))
        else:
            g.related_requirements = sorted(set(g.related_requirements) | set(c.get("requirements", [])))
            g.evidence_ids = list(dict.fromkeys(g.evidence_ids + c.get("evidence_ids", [])))
    for chk in doc_checks:
        topic = chk["topic"]
        spec = cfg.get(topic, {})
        if topic in gaps:
            g = gaps[topic]
            g.evidence_ids = list(dict.fromkeys(g.evidence_ids + chk["evidence_ids"]))
            if chk.get("detail"):
                g.detail = chk["detail"]
            if chk["passed"] and g.resolved:
                g.resolved_by = list(dict.fromkeys(g.resolved_by + chk["resolved_by"]))
            elif not chk["passed"]:
                g.resolved = False
            continue
        gaps[topic] = Gap(id="", topic=topic, title=spec.get("title", topic), detail=chk["detail"] or spec.get("title", topic),
                          severity=spec.get("severity", "medium"), evidence_ids=chk["evidence_ids"], resolved=chk["passed"], resolved_by=chk["resolved_by"])
    ordered = sorted(gaps.values(), key=lambda g: (g.resolved, {"high": 0, "medium": 1, "low": 2}[g.severity], g.topic))
    for i, g in enumerate(ordered, start=1):
        g.id = f"GAP-{i}"
    return ordered


def build_risks(gaps: list[Gap], kb_by_topic: dict[str, list[dict[str, Any]]], mapping: list[CapabilityMapping], timeline_weeks: float | None,
                conflicts: list[Conflict], auth_review: list[str]) -> list[Risk]:
    risks: list[Risk] = []
    must_reqs = {m.requirement_id for m in mapping if m.priority == "must"}
    for g in gaps:
        kb = kb_by_topic.get(g.topic, [])
        pattern = config()["gap_checks"].get(g.topic, {}).get("incident_match")
        incident = [r for r in kb if r.get("category") == "incident-reports" and not r.get("deprecated")
                    and pattern and re.search(pattern, (r.get("excerpt") or "") + (r.get("title") or ""), re.I)]
        severity = g.severity
        desc = g.detail
        if incident:
            severity = "high"
            desc += f". Internal precedent: {incident[0]['title']}."
        if set(g.related_requirements) & must_reqs and severity == "medium":
            severity = "high"
        if g.topic == "certification_turnaround" and timeline_weeks is not None:
            desc += f" The requested launch window is about {timeline_weeks:g} weeks; an unknown certification duration puts it at risk."
            severity = "high"
        risks.append(Risk(id="", title=g.title, description=desc, severity=severity, category=CATEGORY.get(g.topic, "delivery"),
                          mitigation=MITIGATIONS.get(g.topic, "Clarify with the vendor."), related_requirements=g.related_requirements,
                          evidence_ids=list(dict.fromkeys(g.evidence_ids + [r["evidence_id"] for r in kb[:2]] + [r["evidence_id"] for r in incident[:1]])),
                          status="resolved" if g.resolved else "open", source=f"gap:{g.topic}"))
    for c in conflicts:
        risks.append(Risk(id="", title=f"Conflicting guidance: {c.topic}", description=c.description, severity="medium", category="governance",
                          mitigation=c.resolution, evidence_ids=[s["evidence_id"] for s in c.sources], status="open" if c.needs_human_confirmation else "resolved",
                          source=f"conflict:{c.id}"))
    if auth_review:
        risks.append(Risk(id="", title="Security review required", description="; ".join(auth_review), severity="medium", category="security",
                          mitigation="Schedule a security review of the vendor authentication and tenant model before build.", source="auth"))
    risks.sort(key=lambda r: (r.status == "resolved", {"high": 0, "medium": 1, "low": 2}[r.severity]))
    for i, r in enumerate(risks, start=1):
        r.id = f"RISK-{i}"
    return risks


def build_questions(gaps: list[Gap], vendor: str, context: dict[str, Any], mapping: list[CapabilityMapping]) -> list[VendorQuestion]:
    cfg = config()["gap_checks"]
    must_reqs = {m.requirement_id for m in mapping if m.priority == "must"}
    out = []
    for g in gaps:
        template = cfg.get(g.topic, {}).get("question")
        if not template:
            continue
        values = {"vendor": vendor, **context.get(g.topic, {}), **{k: v for k, v in context.get("_global", {}).items()}}
        try:
            text = template.format_map(_Default(values))
        except Exception:
            text = template
        prio = "P1" if (set(g.related_requirements) & must_reqs or g.severity == "high") else ("P2" if g.severity == "medium" else "P3")
        out.append(VendorQuestion(id="", topic=g.topic, question=text, priority=prio, rationale=g.detail,
                                  related_requirements=g.related_requirements, evidence_ids=g.evidence_ids,
                                  status="answered" if g.resolved else "open"))
    out.sort(key=lambda q: (q.status == "answered", q.priority))
    for i, q in enumerate(out, start=1):
        q.id = f"Q-{i}"
    return out


class _Default(dict):
    def __missing__(self, key: str) -> str:
        return "the relevant operations" if key in {"ops", "create_ops"} else ("the relevant fields" if key == "fields" else key)


def detect_conflicts(kb_results: list[dict[str, Any]], kb_lookup: dict[str, dict[str, Any]]) -> list[Conflict]:
    """Deprecated documents that were retrieved alongside (or superseded by) approved ones."""
    conflicts = []
    seen = set()
    for r in kb_results:
        if not r.get("deprecated") or r["document_id"] in seen:
            continue
        seen.add(r["document_id"])
        newer_id = r.get("superseded_by")
        newer = kb_lookup.get(newer_id) if newer_id else None
        sources = [{"evidence_id": r["evidence_id"], "document_id": r["document_id"], "title": r.get("title"), "status": r.get("status"),
                    "version": r.get("version"), "statement": r.get("excerpt", "")[:240]}]
        if newer:
            sources.append({"evidence_id": newer["evidence_id"], "document_id": newer["document_id"], "title": newer.get("title"),
                            "status": newer.get("status"), "version": newer.get("version"), "statement": newer.get("excerpt", "")[:240]})
        conflicts.append(Conflict(
            id=f"CONFLICT-{len(conflicts) + 1}", topic=r.get("title") or r["document_id"],
            description=(f"Deprecated document {r['document_id']} ({r.get('title')}) gives guidance that differs from "
                         f"{newer['document_id'] + ' (' + newer.get('title', '') + ')' if newer else 'the current approved standards'}."),
            sources=sources,
            resolution=(f"Follow {newer['document_id']} (approved, newer). The deprecated document is kept as history only." if newer
                        else "Superseding document not retrieved; confirm current guidance with the document owner."),
            needs_human_confirmation=newer is None))
    return conflicts


def clarification_contract_drift(vendor_model) -> list[dict[str, Any]]:
    drift = []
    for op in vendor_model.documented_ops:
        if op["source"] == "clarification":
            drift.append({"endpoint": f"{op['method']} {op['path']}", "evidence_id": op["evidence_id"]})
    return drift


_ = re
