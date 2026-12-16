"""Before/after comparison between two assessments of the same project."""

from __future__ import annotations

from typing import Any

from app.analysis.builder import requirement_key


def diff_assessments(before: dict[str, Any] | None, after: dict[str, Any]) -> dict[str, Any]:
    if not before:
        return {}
    b_map = {requirement_key(m["requirement"]): m for m in before.get("capability_mapping", [])}
    a_map = {requirement_key(m["requirement"]): m for m in after.get("capability_mapping", [])}
    classification_changes = []
    for key, m in a_map.items():
        old = b_map.get(key)
        if old is None:
            classification_changes.append({"requirement_id": m["requirement_id"], "requirement": m["requirement"], "before": None,
                                           "after": m["classification"], "change": "added"})
        elif old["classification"] != m["classification"]:
            classification_changes.append({"requirement_id": m["requirement_id"], "requirement": m["requirement"], "before": old["classification"],
                                           "after": m["classification"], "change": "changed",
                                           "new_evidence": sorted(set(m["evidence_ids"]) - set(old["evidence_ids"]))[:10]})
    for key, m in b_map.items():
        if key not in a_map:
            classification_changes.append({"requirement_id": m["requirement_id"], "requirement": m["requirement"], "before": m["classification"],
                                           "after": None, "change": "removed"})

    def open_gaps(a):
        return {g["topic"]: g for g in a.get("missing_information", []) if not g.get("resolved")}

    def open_questions(a):
        return {q["topic"]: q for q in a.get("vendor_questions", []) if q.get("status") == "open"}

    bg, ag = open_gaps(before), open_gaps(after)
    bq, aq = open_questions(before), open_questions(after)
    b_comp = {c["key"]: c for c in before.get("component_decisions", [])}
    comp_changes = [{"component": c["name"], "before": b_comp[c["key"]]["action"] if c["key"] in b_comp else None, "after": c["action"]}
                    for c in after.get("component_decisions", []) if c["key"] not in b_comp or b_comp[c["key"]]["action"] != c["action"]]
    a_keys = {c["key"] for c in after.get("component_decisions", [])}
    comp_changes += [{"component": c["name"], "before": c["action"], "after": None} for k, c in b_comp.items() if k not in a_keys]
    b_risk = {r["source"] or r["title"]: r for r in before.get("risks", [])}
    a_risk = {r["source"] or r["title"]: r for r in after.get("risks", [])}

    def score(a):
        return (a.get("coverage") or {}).get("score")

    def ready(a):
        return (a.get("readiness") or {}).get("state")

    return {
        "coverage": {"before": score(before), "after": score(after)},
        "readiness": {"before": ready(before), "after": ready(after)},
        "classification_changes": classification_changes,
        "gaps_resolved": [ {"topic": t, "title": g["title"]} for t, g in bg.items() if t not in ag],
        "gaps_new": [{"topic": t, "title": g["title"]} for t, g in ag.items() if t not in bg],
        "questions_answered": [{"topic": t, "question": q["question"]} for t, q in bq.items() if t not in aq],
        "questions_new": [{"topic": t, "question": q["question"]} for t, q in aq.items() if t not in bq],
        "component_changes": comp_changes,
        "risks_resolved": [r["title"] for k, r in b_risk.items() if r["status"] == "open" and (k not in a_risk or a_risk[k]["status"] == "resolved")],
        "risks_new": [r["title"] for k, r in a_risk.items() if k not in b_risk and r["status"] == "open"],
        "evidence_added": len(set(after.get("evidence", {})) - set(before.get("evidence", {}))),
    }
