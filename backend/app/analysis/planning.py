"""Integration planning outputs: options and trade-offs, phased plan, tests, rollout, metrics, auth assessment."""

from __future__ import annotations

from typing import Any

from app.analysis.vendor import VendorModel
from app.schemas import AuthAssessment, CapabilityMapping, ComponentDecision, Gap, Option, PlanPhase, Risk, VendorQuestion

TRADEOFF_DIMENSIONS = ["Engineering effort", "Maintainability", "Vendor dependency", "Time to market", "Reliability", "Reusability",
                       "Customer experience"]


def options(mapping: list[CapabilityMapping], decisions: list[ComponentDecision], vendor: str) -> list[Option]:
    confirmed = [m for m in mapping if m.classification in {"SUPPORTED", "PARTIALLY_SUPPORTED"}]
    open_must = [m for m in mapping if m.priority == "must" and m.classification not in {"SUPPORTED", "PARTIALLY_SUPPORTED"}]
    builds = [d.name for d in decisions if d.action == "BUILD"]
    extends = [d.name for d in decisions if d.action == "EXTEND"]
    out = [Option(
        key="A", title="Full scope after vendor confirmation",
        description=f"Resolve all open vendor questions first, then build {', '.join(builds) or 'the adapter'} and extend "
                    f"{', '.join(extends) or 'no existing services'} for every requirement.",
        scope=[m.requirement for m in mapping], deferred=[],
        tradeoffs={
            "Engineering effort": "Single build pass; no rework for deferred features.",
            "Maintainability": "One adapter contract implemented completely.",
            "Vendor dependency": "Start date depends on vendor answers.",
            "Time to market": "Slower start; blocked until clarifications arrive." if open_must else "No blocking unknowns.",
            "Reliability": "Highest — every behaviour confirmed before build.",
            "Reusability": "Adapter reuses existing provider interface and shared services.",
            "Customer experience": "Feature parity at launch.",
        }, recommended=not open_must)]
    if open_must:
        out.append(Option(
            key="B", title="Phased: launch confirmed capabilities, gate the rest",
            description="Build the adapter for documented capabilities now; keep unconfirmed must-have capabilities behind adapter capability flags "
                        "and enable them once the vendor confirms. Requires product sign-off on the reduced launch scope.",
            scope=[m.requirement for m in confirmed], deferred=[f"{m.requirement_id}: {m.requirement}" for m in open_must],
            tradeoffs={
                "Engineering effort": "Slightly more: capability flags and a second release for deferred items.",
                "Maintainability": "Capability flags already exist in the provider pattern; low extra complexity.",
                "Vendor dependency": "Build can start immediately; deferred items still depend on vendor.",
                "Time to market": "Faster for confirmed scope.",
                "Reliability": "Unconfirmed behaviours are disabled rather than guessed.",
                "Reusability": "Same as option A.",
                "Customer experience": "Missing must-have features at launch: " + ", ".join(m.requirement_id for m in open_must) + ".",
            }, recommended=True))
    return out


def plan(mapping: list[CapabilityMapping], decisions: list[ComponentDecision], questions: list[VendorQuestion], risks: list[Risk],
         kb_refs: list[str], vendor: str) -> list[PlanPhase]:
    open_q = [q for q in questions if q.status == "open"]
    phases = []
    if open_q:
        phases.append(PlanPhase(phase="Phase 0 — Vendor clarification", goal="Close blocking documentation gaps",
                                items=[f"{q.id} ({q.priority}): {q.question}" for q in open_q],
                                exit_criteria=["Written vendor answers stored as approved clarifications", "Assessment re-run with clarifications"]))
    builds = [d for d in decisions if d.action in {"BUILD", "EXTEND"}]
    phases.append(PlanPhase(phase="Phase 1 — Adapter and authentication", goal=f"Connect to {vendor} sandbox through the provider interface",
                            items=[f"{d.action}: {d.name} — {d.required_changes[0]}" for d in builds if "webhook" not in d.key]
                            + ["Configure tenant-scoped credentials in the identity service"],
                            exit_criteria=["Contract tests pass against the sandbox for every mapped operation"]))
    wh = [d for d in decisions if "webhook" in d.key]
    if wh:
        phases.append(PlanPhase(phase="Phase 2 — Events and status", goal="Event-driven status updates with reconciliation",
                                items=[f"{d.action}: {d.name} — {', '.join(d.required_changes[:3])}" for d in wh]
                                + ["Reconciliation job for non-terminal records"],
                                exit_criteria=["Duplicate, out-of-order and signature-failure tests pass"]))
    phases.append(PlanPhase(phase=f"Phase {len(phases)} — Certification and pilot", goal="Vendor certification and internal pilot tenant",
                            items=["Complete vendor certification checklist", "Enable for an internal pilot tenant behind a feature flag",
                                   "Verify required metrics and alerts"],
                            exit_criteria=["Certification approved", "One week of pilot without paging alerts"], evidence_ids=kb_refs[:3]))
    phases.append(PlanPhase(phase=f"Phase {len(phases)} — Rollout", goal="Gradual tenant enablement",
                            items=["Enable per tenant", "Monitor error rate, latency and event lag", "Publish runbook"],
                            exit_criteria=["Success metrics met for enabled tenants"]))
    return phases


def testing_strategy(mapping: list[CapabilityMapping], gaps: list[Gap], vendor_model: VendorModel, concepts: set[str]) -> list[dict[str, Any]]:
    topics = {g.topic for g in gaps}
    tests = [
        {"area": "Happy paths", "cases": [f"{m.requirement_id}: {m.requirement}" for m in mapping if m.classification in {"SUPPORTED", "PARTIALLY_SUPPORTED"}]},
        {"area": "Invalid inputs", "cases": ["Schema validation failures map to Harbor error codes", "Vendor 4xx errors are translated, not surfaced verbatim"]},
        {"area": "Authorization boundaries", "cases": ["Expired/invalid vendor token triggers one refresh then fails closed", "Missing internal scope is rejected"]},
        {"area": "Tenant isolation", "cases": ["Tenant A credentials never used for tenant B", "Events that cannot be attributed to exactly one tenant are rejected"]},
        {"area": "Timeouts", "cases": ["Timeout on create is treated as unknown outcome and reconciled by lookup before retry"]},
    ]
    if "dedupe" in concepts or "idempotency" in topics:
        tests.append({"area": "Duplicate requests", "cases": ["Same idempotency key twice returns the original result", "Same key with different body returns 409"]})
    if "rate_limits" in topics or vendor_model.metadata.get("rate_limit_signals", {}).get("documents_429"):
        tests.append({"area": "Rate limiting", "cases": ["429 honours Retry-After", "Client-side limiter keeps load under documented limits"]})
    if vendor_model.webhooks or "webhook_retries" in topics:
        tests.append({"area": "Webhook retries", "cases": ["Redelivered event is acknowledged and ignored", "Signature failure returns 401 and alerts"]})
        tests.append({"area": "Out-of-order events", "cases": ["Older status arriving after a terminal status is ignored"]})
    tests.append({"area": "Contract compatibility", "cases": ["Pinned API version header sent on every request", "Unknown enum values handled safely"]})
    tests.append({"area": "Partial failures", "cases": ["Batch or multi-step operations report per-item outcomes"]})
    tests.append({"area": "Recovery", "cases": ["Reconciliation job converges state after missed events", "Adapter recovers after vendor outage"]})
    return tests


def rollout(kb_results: list[dict[str, Any]]) -> list[str]:
    steps = ["Launch behind a per-tenant feature flag", "Start with an internal pilot tenant", "Expand only after a week without paging alerts",
             "Emit standard vendor metrics (requests, latency, rate limiting, webhook duplicates, signature failures)"]
    if any("rollout" in (r.get("excerpt") or "").lower() for r in kb_results):
        steps.append("Follow the documented rollout guideline (see evidence)")
    return steps


def success_metrics(success_criteria: list[str], concepts: set[str]) -> list[str]:
    metrics = list(success_criteria)
    metrics += ["Vendor error rate below the alert threshold over the pilot", "p95 vendor latency within the documented SLO"]
    if "dedupe" in concepts:
        metrics.append("Zero duplicate records attributable to retries")
    if concepts & {"notify", "receive_events"}:
        metrics.append("Event-to-update lag within agreed target; reconciliation corrections trend to zero")
    return metrics


def auth_assessment(vm: VendorModel, checks: dict[str, dict[str, Any]], identity_decision: ComponentDecision | None,
                    kb_auth: list[dict[str, Any]]) -> AuthAssessment:
    methods = [{"name": a["name"], "type": a["type"], "flows": list(a["flows"].keys()),
                "token_url": next((f.get("token_url") for f in a["flows"].values() if f.get("token_url")), None)} for a in vm.auth]
    scopes = sorted({s for a in vm.auth for f in a["flows"].values() for s in f["scopes"]})
    lifecycle_secs = vm.sections_with(LIFECYCLE_PATTERNS)
    tl = checks.get("token_lifecycle")
    ti = checks.get("tenant_isolation")
    gaps = []
    if tl and not tl["passed"]:
        gaps.append(tl["detail"])
    if ti and not ti["passed"]:
        gaps.append(ti["detail"])
    reasons = []
    if any(a["type"] == "apiKey" for a in vm.auth):
        reasons.append("Static API key authentication requires a security exception")
    if ti and not ti["passed"]:
        reasons.append("Tenant isolation model at the vendor is unclear")
    if not vm.auth and not vm.sections_with([r"oauth|api key|bearer"]):
        gaps.append("No authentication scheme documented")
    return AuthAssessment(
        methods=methods, scopes=scopes,
        token_lifecycle="; ".join(_matching_sentence(s.text, LIFECYCLE_PATTERNS) for s in lifecycle_secs[:2]) or "Not documented",
        tenant_isolation=(ti["detail"] if ti and not ti["passed"] else "Documented" if ti else "Not assessed"),
        internal_support=(f"{identity_decision.name}: {identity_decision.action} — {identity_decision.rationale}" if identity_decision else "Not found"),
        gaps=gaps, security_review_required=bool(reasons), security_review_reasons=reasons,
        evidence_ids=[a["evidence_id"] for a in vm.auth] + [s.evidence_id for s in lifecycle_secs[:2]] + [r["evidence_id"] for r in kb_auth[:2]]
        + ([f"catalog:{identity_decision.key.split(':', 1)[1]}"] if identity_decision else []),
    )


LIFECYCLE_PATTERNS = [r"expire", r"expires_in", r"valid for", r"lifetime", r"refresh"]


def _matching_sentence(text: str, patterns: list[str]) -> str:
    """First prose sentence matching a pattern (code blocks removed), for compact display."""
    import re as _re

    prose = _re.sub(r"```.*?```", " ", text, flags=_re.S)
    for sentence in _re.split(r"(?<=[.!?])\s+|\n{2,}", prose):
        clean = " ".join(sentence.replace("`", "").split())
        if clean and any(_re.search(p, clean, _re.I) for p in patterns):
            return clean[:200]
    return " ".join(prose.split())[:160]
