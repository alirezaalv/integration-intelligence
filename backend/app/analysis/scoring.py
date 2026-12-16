"""Explainable documentation coverage and rule-based readiness."""

from __future__ import annotations

from app.schemas import CapabilityMapping, Coverage, CoverageRow, ReadinessResult, Risk

WEIGHTS = {"must": 5, "should": 3, "could": 1}
VALUES = {"SUPPORTED": 1.0, "PARTIALLY_SUPPORTED": 0.5}
UNRESOLVED = {"NOT_DOCUMENTED", "UNKNOWN", "CONFLICTING_EVIDENCE"}


def effective_classification(m: CapabilityMapping) -> str:
    if m.review and m.review.action == "override" and m.review.value and m.review.value.get("classification"):
        return m.review.value["classification"]
    return m.classification


def coverage(mapping: list[CapabilityMapping]) -> Coverage:
    rows = []
    num = den = 0.0
    for m in mapping:
        cls = effective_classification(m)
        w = WEIGHTS[m.priority]
        v = VALUES.get(cls, 0.0)
        rows.append(CoverageRow(requirement_id=m.requirement_id, priority=m.priority, weight=w, classification=cls, value=v, contribution=w * v))
        num += w * v
        den += w
    return Coverage(score=round(num / den, 4) if den else 0.0, numerator=num, denominator=den, rows=rows)


def _req(m: CapabilityMapping) -> str:
    """'REQ-3 Customers can cancel a pending transfer': the ID plus the words, so the reason reads on its own."""
    return f"{m.requirement_id} {m.requirement}"


def readiness(mapping: list[CapabilityMapping], risks: list[Risk], auth_known: bool, critical_dependencies: list[str]) -> ReadinessResult:
    rules = []
    reasons: list[str] = []

    def rule(name: str, triggered: bool, outcome: str, detail: str) -> None:
        rules.append({"rule": name, "triggered": triggered, "outcome": outcome, "detail": detail})
        if triggered:
            reasons.append(detail)

    must_unsupported = [m for m in mapping if m.priority == "must" and effective_classification(m) == "EXPLICITLY_UNSUPPORTED"]
    rule("must_have_explicitly_unsupported", bool(must_unsupported), "Blocked",
         "Must-have the vendor says it does not support: " + "; ".join(_req(m) for m in must_unsupported))
    rule("authentication_unknown", not auth_known, "Blocked", "Vendor authentication method could not be determined")
    rule("critical_dependency_unresolved", bool(critical_dependencies), "Blocked",
         "Critical dependency unresolved: " + "; ".join(critical_dependencies))
    must_open = [m for m in mapping if m.priority == "must" and effective_classification(m) in UNRESOLVED]
    rule("must_have_unresolved", bool(must_open), "Needs clarification",
         "Must-have without vendor evidence: " + "; ".join(f"{_req(m)} ({effective_classification(m).replace('_', ' ').lower()})" for m in must_open))
    high_open = [r for r in risks if r.severity == "high" and r.status == "open"]
    rule("high_risk_open", bool(high_open), "Needs clarification", "Open high-severity risk: " + "; ".join(r.title for r in high_open))
    partial_must = [m for m in mapping if m.priority == "must" and effective_classification(m) == "PARTIALLY_SUPPORTED"]
    rule("must_have_partial", bool(partial_must), "Needs clarification",
         "Must-have only partly supported: " + "; ".join(_req(m) for m in partial_must))

    if any(r["triggered"] and r["outcome"] == "Blocked" for r in rules):
        state = "Blocked"
    elif any(r["triggered"] for r in rules):
        state = "Needs clarification"
    else:
        state = "Ready for engineering review"
        reasons.append("All must-have requirements are documented and no high-severity risks are open")
    return ReadinessResult(state=state, reasons=reasons, rules_evaluated=rules)
