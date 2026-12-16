"""Mermaid diagrams generated from structured architecture data (never free text)."""

from __future__ import annotations

import re

from app.schemas import Architecture, ArchitectureEdge, ArchitectureNode, ComponentDecision

CLASS_DEFS = """    classDef reuse fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef modify fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef proposed fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef unresolved fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    classDef external fill:#f4f4f5,stroke:#71717a,color:#27272a"""
KIND_CLASS = {"existing_reuse": "reuse", "existing_modify": "modify", "proposed": "proposed", "unresolved": "unresolved", "external": "external"}


def _id(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "_", text)[:40]


def _label(text: str) -> str:
    return re.sub(r'["<>{}|\[\]()]', "", text)[:90]


def build_architecture(decisions: list[ComponentDecision], services: list[dict], vendor: str, domain_event_topics: list[str]) -> Architecture:
    nodes: dict[str, ArchitectureNode] = {}
    edges: list[ArchitectureEdge] = []
    for d in decisions:
        kind = {"REUSE": "existing_reuse", "EXTEND": "existing_modify", "BUILD": "proposed", "REPLACE": "existing_modify",
                "INVESTIGATE": "unresolved"}[d.action]
        nid = _id(d.key)
        nodes[nid] = ArchitectureNode(id=nid, label=f"{d.name} · {d.action}", kind=kind, evidence_ids=d.evidence_ids[:4],
                                      note="Proposed component" if d.proposal else "")
    vid = "vendor_ext"
    nodes[vid] = ArchitectureNode(id=vid, label=f"{vendor} API", kind="external")
    by_service = {d.key.split(":", 1)[1]: _id(d.key) for d in decisions if d.key.startswith("svc:")}
    adapter = _id("new:adapter") if "new_adapter" in nodes else None
    webhook = _id("new:webhook-handler") if "new_webhook_handler" in nodes else None
    svc_index = {s["name"]: s for s in services}
    for name, nid in by_service.items():
        for dep in svc_index.get(name, {}).get("dependencies", []):
            if dep in by_service:
                edges.append(ArchitectureEdge(source=nid, target=by_service[dep], label="depends on"))
    cores = [d for d in decisions if d.key.startswith("svc:") and "(" in d.name]
    if adapter:
        for c in cores:
            edges.append(ArchitectureEdge(source=_id(c.key), target=adapter, label="provider interface", proposed=True))
        edges.append(ArchitectureEdge(source=adapter, target=vid, label="HTTPS + OAuth", proposed=True))
        if "svc:identity-service" in [d.key for d in decisions]:
            edges.append(ArchitectureEdge(source=adapter, target=_id("svc:identity-service"), label="tenant credentials", proposed=True))
    if webhook:
        edges.append(ArchitectureEdge(source=vid, target=webhook, label="webhooks", proposed=True))
        for c in cores:
            edges.append(ArchitectureEdge(source=webhook, target=_id(c.key), label="apply status", proposed=True))
    for d in decisions:
        if d.action == "INVESTIGATE" and d.key.startswith("vendor:"):
            edges.append(ArchitectureEdge(source=vid, target=_id(d.key), label="unconfirmed", proposed=True))
    assumptions = ["Amber components are proposals, not existing code.", "Red components depend on unconfirmed vendor behaviour."]
    if domain_event_topics:
        assumptions.append("Status notifications flow through existing event topics: " + ", ".join(domain_event_topics))
    arch = Architecture(nodes=list(nodes.values()), edges=_dedupe(edges), assumptions=assumptions)
    arch.diagrams = {
        "current": current_state(decisions, services, vendor),
        "proposed": flowchart(arch),
        "sequence": sequence(decisions, vendor),
        "failure": failure_sequence(decisions, vendor),
    }
    return arch


def _dedupe(edges: list[ArchitectureEdge]) -> list[ArchitectureEdge]:
    seen, out = set(), []
    for e in edges:
        k = (e.source, e.target, e.label)
        if k not in seen and e.source != e.target:
            seen.add(k)
            out.append(e)
    return out


def flowchart(arch: Architecture) -> str:
    lines = ["flowchart LR"]
    for n in arch.nodes:
        shape = f'(["{_label(n.label)}"])' if n.kind == "external" else f'["{_label(n.label)}"]'
        lines.append(f"    {n.id}{shape}:::{KIND_CLASS[n.kind]}")
    for e in arch.edges:
        arrow = "-.->" if e.proposed else "-->"
        lines.append(f'    {e.source} {arrow}|"{_label(e.label)}"| {e.target}' if e.label else f"    {e.source} {arrow} {e.target}")
    lines.append(CLASS_DEFS)
    return "\n".join(lines)


def current_state(decisions: list[ComponentDecision], services: list[dict], vendor: str) -> str:
    existing = [d for d in decisions if d.existing and d.key.startswith("svc:")]
    names = {d.key.split(":", 1)[1] for d in existing}
    lines = ["flowchart LR"]
    for d in existing:
        lines.append(f'    {_id(d.key)}["{_label(d.name)}"]:::reuse')
    for s in services:
        if s["name"] in names:
            for dep in s.get("dependencies", []):
                if dep in names:
                    lines.append(f"    {_id('svc:' + s['name'])} --> {_id('svc:' + dep)}")
    lines.append(f'    vendor_ext(["{_label(vendor)} — not integrated"]):::external')
    lines.append(CLASS_DEFS)
    return "\n".join(lines)


def sequence(decisions: list[ComponentDecision], vendor: str) -> str:
    core = next((d for d in decisions if d.key.startswith("svc:") and "(" in d.name), None)
    core_name = core.name.split(" (")[0] if core else "Domain service"
    has_wh = any("webhook" in d.key for d in decisions)
    has_notify = any("notification" in d.key for d in decisions)
    lines = ["sequenceDiagram", "    autonumber", "    participant C as Client", f"    participant S as {_label(core_name)}",
             "    participant A as New adapter (proposed)", f"    participant V as {_label(vendor)}"]
    if has_wh:
        lines.append("    participant W as Webhook handler (proposed)")
    if has_notify:
        lines.append("    participant N as notification-service")
    lines += ["    C->>S: Request with Idempotency-Key", "    S->>S: Internal idempotency check", "    S->>A: Provider interface call",
              "    A->>V: Vendor API request (OAuth bearer)", "    V-->>A: Accepted (async)", "    A-->>S: Mapped status", "    S-->>C: 202 Accepted"]
    if has_wh:
        lines += ["    V->>W: Status event (signed)", "    W->>W: Verify signature, dedupe event id", "    W->>S: Apply status via state machine"]
    if has_notify:
        lines += ["    S-)N: Status-changed domain event", "    N-->>C: Customer notification"]
    return "\n".join(lines)


def failure_sequence(decisions: list[ComponentDecision], vendor: str) -> str:
    unconfirmed = any(d.action == "INVESTIGATE" and "idempot" in (d.key + d.name).lower() for d in decisions)
    note = "No blind retry: idempotency unconfirmed" if unconfirmed else "Retry only with the same idempotency key"
    lines = ["sequenceDiagram", "    autonumber", "    participant S as Domain service", "    participant A as New adapter (proposed)",
             f"    participant V as {_label(vendor)}", "    participant R as Reconciliation job (proposed)",
             "    S->>A: Create request", "    A->>V: POST (timeout)", "    V--xA: No response", "    A-->>S: Unknown outcome",
             f"    Note over S,A: {note}", "    A->>V: Look up by reference", "    alt Found",
             "        V-->>A: Existing record", "        A-->>S: Apply status", "    else Not found", "        A->>V: Retry with same key",
             "    end", "    R->>V: Poll non-terminal records", "    V-->>R: Current status", "    R->>S: Apply missed transitions"]
    return "\n".join(lines)


def validate_mermaid(source: str) -> list[str]:
    """Light structural validation (full validation happens in the browser renderer)."""
    problems = []
    first = source.strip().splitlines()[0] if source.strip() else ""
    if not re.match(r"^(flowchart|graph|sequenceDiagram)\b", first):
        problems.append("Unknown diagram type")
    if re.search(r"<script|javascript:|click\s", source, re.I):
        problems.append("Interactive/script content is not allowed")
    unquoted = re.sub(r'"[^"]*"', "", source)
    if first.startswith(("flowchart", "graph")) and (unquoted.count("[") != unquoted.count("]") or unquoted.count("(") != unquoted.count(")")):
        problems.append("Unbalanced brackets")
    return problems
