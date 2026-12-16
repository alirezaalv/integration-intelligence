---
name: architecture-discovery
description: Investigate the internal platform (service catalog, codebase, architecture decisions, previous integrations) to find reusable components, boundaries and dependencies.
triggers:
  intents: [new_integration]   # the only intent that runs a full analysis today
  always_for_domains: true
allowed_tools: [get_service_catalog, search_codebase, find_similar_integrations, search_knowledge_base]
# tool_plan: discovery steps run exactly as written. Later-phase steps need discovery results,
# so app/agent/planner.py builds their final arguments; the entries here document them.
tool_plan:
  - tool: get_service_catalog
    args: { domain: "{domain}" }
    phase: discovery
  - tool: find_similar_integrations
    args: { integration_domain: "{domain}", required_capabilities: "{required_capabilities}" }
    phase: discovery
  - tool: search_knowledge_base
    args: { query: "{domain} provider adapter integration pattern architecture decision", top_k: 6 }
    phase: discovery
  - tool: search_codebase
    args: { query: "{interfaces}|{capability_symbols}", allowed_repository_id: "harbor-platform", max_results: 40, context_lines: 6 }
    phase: investigation
  - tool: search_codebase
    args: { query: "enum {status_type}", allowed_repository_id: "harbor-platform", max_results: 3, context_lines: 10 }
    phase: followup
analyzers: [platform_capabilities, component_decisions, dependency_map]
---

# Architecture discovery

**Goal:** find what the platform already has, so the plan reuses or extends it instead of rebuilding it.

**Runs when:** the request has a domain (payments, CRM, …).

**Tools:** `get_service_catalog`, `find_similar_integrations`, `search_knowledge_base`, `search_codebase`.

## Steps
1. Look up the domain in the service catalog: services, owners, interfaces, dependencies.
2. Find similar past integrations and their lessons learned.
3. Find the current architecture decisions for the domain. Prefer approved documents; treat deprecated ones only as conflicting evidence.
4. Search the code for the interfaces from step 1 and for capability names (for example idempotency, cancellation, notification) to confirm they exist. These terms are combined into one search to save tool calls.
5. If the vendor has a status list, read the platform's status enum and check whether the mapping needs new values.

## Rules
For each component, choose one action:
- **REUSE:** it already does the job.
- **EXTEND:** it exists but needs changes for this vendor.
- **BUILD:** nothing exists yet (usually the vendor adapter and webhook handler).
- **INVESTIGATE:** the decision waits on information the vendor hasn't documented.

## Evidence
Each existing component cites a `catalog:` entry and, where found, a `code:` line.

## Output
`existing_services`, `existing_integrations`, `component_decisions`, `dependencies`.

## If something fails
If code search fails, decisions rest on catalog evidence only, and the failed call is shown in the trace.

## Example
For a new payments vendor: finds `IPaymentProvider`, `IdempotencyService`, the Atlas adapter and ADR-007. Recommends building a new adapter that implements the existing interface.
