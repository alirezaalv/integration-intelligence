"""Claim construction for validate_evidence and final output validation."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.diagrams import validate_mermaid
from app.schemas import Assessment

ABSENCE_TERMS = {"cancel": ["cancel"], "dedupe": ["idempotency", "idempotent"], "notify": ["webhook"], "receive_events": ["webhook"],
                 "changes": ["changes"], "multi_institution": ["institution"]}


def build_claims(draft: Assessment, documents: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    claims: list[dict[str, Any]] = []
    openapi_docs = [d["id"] for d in documents if d["kind"] == "openapi"]
    for m in draft.capability_mapping:
        vendor_eids = [e for e in m.evidence_ids if e.startswith(("openapi:", "doc:")) and draft.evidence.get(e) and draft.evidence[e].source_type != "requirement"]
        not_documented = [c for c, v in m.concept_results.items() if v == "not_documented"]
        # Any requirement whose vendor finding rests on missing documentation is verified as an absence claim.
        if not_documented and openapi_docs and len(not_documented) == len(m.concept_results):
            absent = [t for c in not_documented for t in ABSENCE_TERMS.get(c, [])]
            claims.append({"claim_id": f"map:{m.requirement_id}", "text": m.vendor_capability, "claim_type": "absence",
                           "evidence_ids": [f"openapi:{d}#/paths" for d in openapi_docs], "absent_terms": absent})
            continue
        # The positive assertion only: caveats ("... is unclear") on partial findings are not claims about the source.
        stated = m.vendor_capability if m.classification == "SUPPORTED" else ""
        text = f"{m.requirement}. {stated} {' '.join(m.endpoints)}"
        claims.append({"claim_id": f"map:{m.requirement_id}", "text": text[:1000], "claim_type": "presence", "evidence_ids": vendor_eids[:8]})
    for d in draft.component_decisions:
        if not d.existing:
            continue
        ev = [e for e in d.evidence_ids if e.startswith(("code:", "catalog:"))][:6]
        claims.append({"claim_id": f"comp:{d.key}", "text": f"{d.name}. {d.current_responsibility}"[:1000], "claim_type": "presence", "evidence_ids": ev})
    all_ids = list(draft.evidence.keys())[:400]
    return claims, all_ids


def validate_output(assessment: Assessment, llm_citations: list[str] | None = None) -> dict[str, Any]:
    problems: list[str] = []
    known = set(assessment.evidence)
    for m in assessment.capability_mapping:
        missing = [e for e in m.evidence_ids if e not in known]
        if missing:
            problems.append(f"{m.requirement_id}: unknown evidence {missing}")
        if m.classification == "EXPLICITLY_UNSUPPORTED" and not any(e.startswith(("doc:", "openapi:")) for e in m.evidence_ids):
            problems.append(f"{m.requirement_id}: EXPLICITLY_UNSUPPORTED without a vendor source")
        if m.classification in {"SUPPORTED", "PARTIALLY_SUPPORTED"} and not m.evidence_ids:
            problems.append(f"{m.requirement_id}: {m.classification} without evidence")
    for d in assessment.component_decisions:
        if d.existing and not d.evidence_ids:
            problems.append(f"Component {d.name}: existing component without evidence")
    for name, src in assessment.architecture.diagrams.items():
        for p in validate_mermaid(src):
            problems.append(f"Diagram {name}: {p}")
    bad_citations = [c for c in (llm_citations or []) if c not in known]
    if bad_citations:
        problems.append(f"LLM summary cited unknown evidence: {bad_citations[:5]}")
    unverified = [m.requirement_id for m in assessment.capability_mapping if m.verification.semantic_support in {"not_supported", "contradicted"}]
    weak = [m.requirement_id for m in assessment.capability_mapping if m.verification.semantic_support == "weak"]
    return {"ok": not problems, "problems": problems, "unverified_findings": unverified, "weakly_supported_findings": weak,
            "bad_llm_citations": bad_citations, "evidence_count": len(known)}


_ = re
