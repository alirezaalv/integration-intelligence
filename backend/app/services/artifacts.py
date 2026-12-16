"""Deliverables generated from a stored assessment.

Every artifact is rendered from the structured assessment by templates (generated_by="template"). Nothing here invents
estimates, confidence percentages or business outcomes: content is limited to what the assessment contains.
"""

from __future__ import annotations

import csv
import io
from typing import Any

ARTIFACT_KINDS = {
    "prd": "Product requirements document",
    "tech_spec": "Technical specification",
    "vendor_questionnaire": "Vendor questionnaire",
    "user_stories": "Jira-ready user stories",
    "test_plan": "QA test plan",
    "architecture": "Architecture diagram",
    "rollout_plan": "Rollout plan",
}


def _vendor(a: dict[str, Any]) -> str:
    return a.get("vendor_name") or "the vendor"


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "- None recorded"


def _cite(ids: list[str], limit: int = 3) -> str:
    return " ".join(f"`{i}`" for i in ids[:limit])


LABELS = {"SUPPORTED": "Supported", "PARTIALLY_SUPPORTED": "Partially supported", "NOT_DOCUMENTED": "Not documented",
          "EXPLICITLY_UNSUPPORTED": "Explicitly unsupported", "UNKNOWN": "Unknown", "CONFLICTING_EVIDENCE": "Conflicting evidence"}


def _effective(m: dict[str, Any]) -> str:
    return LABELS.get(m["classification"], m["classification"])


def _capability(text: str) -> str:
    """Turn a requirement sentence into the object of "I want ..." without inventing content."""
    import re

    t = text.strip().rstrip(".")
    m = re.match(r"^(?:customers?|users?|we|the (?:system|platform)|harbor)\s+(?:can|should|must|need to|needs to|want to|are able to|is able to)\s+(.*)$",
                 t, re.I)
    if m:
        return "to " + m.group(1)
    m = re.match(r"^(?:be able to|ability to)\s+(.*)$", t, re.I)
    if m:
        return "to " + m.group(1)
    return "the platform to " + t[0].lower() + t[1:]


def generate(kind: str, a: dict[str, Any]) -> dict[str, Any]:
    if kind not in ARTIFACT_KINDS:
        raise ValueError(f"Unknown artifact kind {kind}")
    fn = {"prd": prd, "tech_spec": tech_spec, "vendor_questionnaire": questionnaire, "user_stories": user_stories,
          "test_plan": test_plan, "architecture": architecture, "rollout_plan": rollout_plan}[kind]
    content_md, content_json = fn(a)
    return {"kind": kind, "title": f"{ARTIFACT_KINDS[kind]} — {_vendor(a)}", "content_md": content_md, "content_json": content_json}


def prd(a):
    v = _vendor(a)
    mapping = a.get("capability_mapping", [])
    rows = "\n".join(f"| {m['requirement_id']} | {m['requirement']} | {m['priority'].upper()} | {_effective(m)} |" for m in mapping)
    open_q = [q for q in a.get("vendor_questions", []) if q["status"] == "open"]
    cov = a.get("coverage") or {}
    ready = a.get("readiness") or {}
    rec = next((o for o in a.get("implementation_options", []) if o.get("recommended")), None)
    md = f"""# PRD: {v} integration

> Generated from assessment data by template. Review before sharing.

## Summary
{a.get('executive_summary', '')}

## Objectives
{_bullets(a.get('business_objectives', []))}

## Requirements
| ID | Requirement | Priority | Vendor support |
|---|---|---|---|
{rows}

## Constraints
{_bullets([c['text'] for c in a.get('constraints', [])])}

## Scope recommendation
{('**' + rec['title'] + '** — ' + rec['description']) if rec else a.get('recommended_approach', '')}

{('Deferred until confirmed:' + chr(10) + _bullets(rec.get('deferred', []))) if rec and rec.get('deferred') else ''}

## Success criteria
{_bullets(a.get('success_criteria', []) or a.get('success_metrics', []))}

## Open questions for {v}
{_bullets([f"{q['id']} ({q['priority']}): {q['question']}" for q in open_q])}

## Readiness
- Documentation coverage: {round((cov.get('score') or 0) * 100)}% ({cov.get('numerator')}/{cov.get('denominator')} weighted points)
- State: **{ready.get('state', 'n/a')}**
{_bullets(ready.get('reasons', []))}

## Assumptions
{_bullets(a.get('assumptions', []))}
"""
    return md, {"requirements": mapping, "open_questions": open_q, "coverage": cov, "readiness": ready}


def tech_spec(a):
    v = _vendor(a)
    comps = a.get("component_decisions", [])
    rows = "\n".join(f"| {c['name']} | {c['action']} | {'; '.join(c.get('required_changes', [])[:3])} | {_cite(c.get('evidence_ids', []), 2)} |"
                     for c in comps)
    api = a.get("api_metadata", {})
    ops = [c for c in a.get("vendor_capabilities", []) if c["kind"] in {"operation", "documented_operation"}]
    auth = a.get("authentication", {})
    deps = a.get("dependencies", [])
    md = f"""# Technical specification: {v} integration

> Generated from assessment data by template. Proposed components are recommendations, not existing code.

## Vendor API
- Title: {api.get('title', 'n/a')} · version {api.get('version', 'n/a')} · OpenAPI {api.get('openapi_version', 'n/a')}
{_bullets([f"`{o.get('method', '')} {o.get('path', '')}` — {o.get('summary', '')} ({o['source']})" for o in ops])}

## Components
| Component | Action | Required changes | Evidence |
|---|---|---|---|
{rows}

## Dependencies
{_bullets([f"{d['component']} → {', '.join(d['depends_on'])}" for d in deps])}

## Authentication
{_bullets([f"{m.get('name')}: {m.get('type')} {', '.join(m.get('flows', []))}" for m in auth.get('methods', [])])}
- Token lifecycle: {auth.get('token_lifecycle', 'n/a')}
- Tenant isolation: {auth.get('tenant_isolation', 'n/a')}
- Internal support: {auth.get('internal_support', 'n/a')}
- Security review required: {'yes' if auth.get('security_review_required') else 'no'}
{_bullets(auth.get('security_review_reasons', []))}

## Architecture (proposed)
```mermaid
{a.get('architecture', {}).get('diagrams', {}).get('proposed', '')}
```

## Failure handling
```mermaid
{a.get('architecture', {}).get('diagrams', {}).get('failure', '')}
```

## Risks
{_bullets([f"[{r['severity']}] {r['title']} — mitigation: {r['mitigation']}" for r in a.get('risks', []) if r['status'] == 'open'])}
"""
    return md, {"components": comps, "dependencies": deps, "authentication": auth, "operations": ops}


def questionnaire(a):
    v = _vendor(a)
    qs = [q for q in a.get("vendor_questions", []) if q["status"] == "open"]
    md = f"# Vendor questionnaire: {v}\n\n> Questions generated from documentation gaps found in the assessment.\n\n"
    for q in qs:
        md += f"## {q['id']} ({q['priority']}) — {q['topic'].replace('_', ' ')}\n{q['question']}\n\n_Why we ask:_ {q.get('rationale', '')}\n\n"
    if not qs:
        md += "No open questions.\n"
    rows = [{"id": q["id"], "priority": q["priority"], "topic": q["topic"], "question": q["question"], "rationale": q.get("rationale", ""),
             "related_requirements": ", ".join(q.get("related_requirements", []))} for q in qs]
    return md, {"rows": rows}


def user_stories(a):
    v = _vendor(a)
    rows, md = [], f"# User stories: {v} integration\n\n> Generated by template from the requirement mapping. No estimates are included.\n\n"
    for m in a.get("capability_mapping", []):
        blocked = m["classification"] not in {"SUPPORTED", "PARTIALLY_SUPPORTED"}
        story = f"As a Harbor customer, I want {_capability(m['requirement'])}, so that the {v} integration meets {m['requirement_id']}."
        criteria = [f"Given the {v} adapter is enabled for my tenant, when I use this capability, then the result is consistent with {', '.join(m['endpoints']) or 'the vendor contract'}."]
        if m.get("missing_information"):
            criteria.append(f"Given the open item(s) {', '.join(m['missing_information'])}, when the vendor has confirmed them, then the behaviour matches the confirmed contract.")
        if blocked:
            criteria.append("Given the capability is not confirmed by the vendor, when a customer attempts it, then a clear 'not available' response is returned.")
        labels = ["integration", (a.get("domain") or "general")] + (["blocked-by-vendor"] if blocked else [])
        md += f"## {m['requirement_id']}: {m['requirement']}\n{story}\n\n**Acceptance criteria**\n{_bullets(criteria)}\n\nPriority: {m['priority'].upper()} · Labels: {', '.join(labels)}\n\n"
        rows.append({"key": m["requirement_id"], "summary": m["requirement"], "story": story, "acceptance_criteria": " | ".join(criteria),
                     "priority": m["priority"], "labels": ",".join(labels), "vendor_support": _effective(m)})
    return md, {"rows": rows}


def test_plan(a):
    v = _vendor(a)
    md = f"# QA test plan: {v} integration\n\n> Generated by template from the assessment.\n\n"
    rows = []
    for area in a.get("testing_strategy", []):
        md += f"## {area['area']}\n{_bullets(area['cases'])}\n\n"
        rows += [{"area": area["area"], "case": c} for c in area["cases"]]
    return md, {"rows": rows}


def architecture(a):
    d = a.get("architecture", {}).get("diagrams", {})
    md = f"# Architecture: {_vendor(a)} integration\n\nLegend: green = reuse, blue = modify, amber = proposed new, red = unresolved.\n\n"
    for name, title in (("current", "Current state"), ("proposed", "Proposed state"), ("sequence", "Main sequence"), ("failure", "Failure and recovery")):
        if d.get(name):
            md += f"## {title}\n```mermaid\n{d[name]}\n```\n\n"
    md += "## Assumptions\n" + _bullets(a.get("architecture", {}).get("assumptions", []))
    return md, {"diagrams": d, "nodes": a.get("architecture", {}).get("nodes", []), "edges": a.get("architecture", {}).get("edges", [])}


def rollout_plan(a):
    v = _vendor(a)
    md = f"# Rollout plan: {v} integration\n\n> Generated by template. No durations are estimated.\n\n"
    for p in a.get("implementation_plan", []):
        md += f"## {p['phase']}\n_Goal:_ {p['goal']}\n\n{_bullets(p['items'])}\n\n"
        if p.get("exit_criteria"):
            md += "Exit criteria:\n" + _bullets(p["exit_criteria"]) + "\n\n"
    md += "## Rollout steps\n" + _bullets(a.get("rollout_strategy", [])) + "\n\n## Success metrics\n" + _bullets(a.get("success_metrics", []))
    return md, {"phases": a.get("implementation_plan", []), "rollout": a.get("rollout_strategy", []), "metrics": a.get("success_metrics", [])}


def to_csv(content_json: dict[str, Any] | None) -> str:
    rows = (content_json or {}).get("rows")
    if not rows:
        raise ValueError("This artifact has no tabular rows to export as CSV")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        # Neutralise spreadsheet formula injection from untrusted document text.
        w.writerow({k: ("'" + str(v)) if str(v)[:1] in {"=", "+", "-", "@"} else v for k, v in r.items()})
    return buf.getvalue()


def assessment_markdown(a: dict[str, Any]) -> str:
    v = _vendor(a)
    cov = a.get("coverage") or {}
    ready = a.get("readiness") or {}
    run = a.get("run", {})
    mapping = "\n".join(f"| {m['requirement_id']} | {m['requirement']} | {m['priority']} | {_effective(m)} | {m.get('vendor_capability', '')} |"
                        for m in a.get("capability_mapping", []))
    comps = "\n".join(f"| {c['name']} | {c['action']} | {c.get('rationale', '')} |" for c in a.get("component_decisions", []))
    return f"""# Integration assessment: {v}

Mode: {run.get('analysis_mode')} · retrieval: {run.get('retrieval_mode')} · tool calls: {run.get('tool_calls')} · iterations: {run.get('iterations')}

## Executive summary
{a.get('executive_summary', '')}

## Recommended approach
{a.get('recommended_approach', '')}

## Capability mapping
| ID | Requirement | Priority | Classification | Vendor evidence |
|---|---|---|---|---|
{mapping}

## Components
| Component | Action | Rationale |
|---|---|---|
{comps}

## Coverage
{round((cov.get('score') or 0) * 100)}% — {cov.get('formula', '')}

## Readiness: {ready.get('state', 'n/a')}
{_bullets(ready.get('reasons', []))}

## Risks
{_bullets([f"[{r['severity']}/{r['status']}] {r['title']}" for r in a.get('risks', [])])}

## Vendor questions
{_bullets([f"{q['id']} ({q['priority']}, {q['status']}): {q['question']}" for q in a.get('vendor_questions', [])])}

## Conflicts
{_bullets([f"{c['description']} → {c['resolution']}" for c in a.get('conflicts', [])])}

## Next actions
{_bullets(a.get('next_actions', []))}
"""

