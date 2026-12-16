---
name: integration-planning
description: Turn the reviewed assessment into reuse/extend/build decisions, implementation options with trade-offs, an architecture proposal, roadmap, test, rollout and monitoring plans.
triggers:
  intents: [new_integration]   # the only intent that runs a full analysis today
allowed_tools: [search_knowledge_base]
# tool_plan: discovery steps run exactly as written. Later-phase steps need discovery results,
# so app/agent/planner.py builds their final arguments; the entries here document them.
tool_plan:
  - tool: search_knowledge_base
    args: { query: "rollout feature flag monitoring metrics alerts certification checklist vendor onboarding", top_k: 5 }
    phase: investigation
analyzers: [implementation_options, architecture_proposal, delivery_plan]
---

# Integration planning

**Goal:** turn the assessment into a plan engineers can review: what to reuse, extend and build, in what order, how to test it, and how to roll it out.

**Runs when:** every new-integration analysis.

**Tools:** `search_knowledge_base`.

## Steps
1. Turn component findings into REUSE / EXTEND / BUILD / INVESTIGATE decisions.
2. Offer options and compare them in words, with no number estimates:
   - **Full scope** (always), built once the vendor confirms everything.
   - **Phased launch**, when some must-haves are still unconfirmed: ship what is confirmed and keep the rest behind a flag.
3. Propose the target architecture. Label every new component as proposed.
4. Make a phased plan whose first phase answers the blocking vendor questions.
5. Base the test plan on the risks (duplicates, webhooks, tenant isolation, rate limits).
6. Base rollout and monitoring on the internal standards.

## Rules
Unresolved must-haves are never planned as committed work. They appear as decision points.

## Evidence
Plans cite the standards and past integrations they rely on.

## Output
`component_decisions`, `implementation_options`, `architecture`, `plan`, `testing_strategy`, `rollout_strategy`, `success_metrics`.

## If something fails
If only part of the mapping is known, plan the confirmed part and list the rest as open.

## Example
A payments vendor doesn't document cancellation:
- **Option A:** wait for the vendor to confirm.
- **Option B:** launch without cancellation, behind a feature flag.
