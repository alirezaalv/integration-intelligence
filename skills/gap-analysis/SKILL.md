---
name: gap-analysis
description: Map business requirements to vendor and platform capabilities, classify each one, detect documentation gaps and conflicts, and generate prioritized vendor questions.
triggers:
  intents: [new_integration]   # the only intent that runs a full analysis today
  requires_requirements: true
allowed_tools: [search_knowledge_base, validate_evidence, search_codebase]
# tool_plan: discovery steps run exactly as written. Later-phase steps need discovery results,
# so app/agent/planner.py builds their final arguments; the entries here document them.
tool_plan:
  - tool: search_knowledge_base
    for_each: gap_severity_group
    args: { query: "{gap_queries}", top_k: 8 }
    phase: investigation
  - tool: validate_evidence
    args: { claims: "{claims}", evidence_ids: "{evidence_ids}" }
    phase: verification
analyzers: [capability_mapping, risks, vendor_questions, coverage]
---

# Gap analysis

**Goal:** decide, requirement by requirement, what the vendor supports, and what to ask the vendor.

**Runs when:** requirements were found in the request.

**Tools:** `search_knowledge_base`, `validate_evidence`, `search_codebase`.

## Steps
1. For each requirement, find vendor operations that match its action and object.
2. Give it one classification:
   - **SUPPORTED:** a documented operation covers it.
   - **PARTIALLY_SUPPORTED:** covered, but with caveats or only with help from the platform.
   - **NOT_DOCUMENTED:** no evidence either way.
   - **EXPLICITLY_UNSUPPORTED:** a vendor source says it is not supported (quote required).
   - **UNKNOWN:** the vendor documents could not be read.
   - **CONFLICTING_EVIDENCE:** sources disagree.
3. For each documentation gap, find the internal standard that makes it matter (for example idempotency or webhook standards). Gaps are searched in two groups: high severity, then the rest. A matching past incident raises the risk.
4. Write one vendor question per gap, ordered by requirement priority and risk.
5. Check every claim with `validate_evidence`.

## Rules
- Missing documentation is never "unsupported".
- A must-have that is not documented keeps readiness at **Needs clarification**.

## Evidence
Each classification cites vendor evidence, or shows that the vendor contract was checked and has nothing. Mitigations cite internal sources.

## Output
`capability_mapping`, `risks`, `missing_information`, `vendor_questions`, `conflicts`.

## If something fails
`validate_evidence` reports sources that don't exist as problems. Claims that their sources don't back up are marked unverified or weakly supported.

## Example
A must-have "cancel a pending transfer" has no endpoint. The result:
- **Classification:** NOT_DOCUMENTED.
- **Vendor question:** a question about cancellation.
- **Component decision:** INVESTIGATE.
