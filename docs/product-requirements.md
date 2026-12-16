# Product requirements

## Problem

Before building an integration, someone has to find out:
- what the vendor actually documents;
- what the platform already has;
- what is missing;
- what to ask the vendor.

That means digging through API references, internal docs, code and past projects. It is slow, and the conclusions rarely say where they came from.

## Who it is for

| Who | What they need |
|---|---|
| Product managers | Per requirement: what is supported, what is missing, what to ask the vendor |
| Engineers and architects | What to reuse, extend or build, with links to the code |
| Reviewers (security, QA, delivery) | Evidence they can check, open risks, and a readiness state |

## Goals

1. Turn a request and vendor docs into a structured report.
2. Link every finding to its source.
3. Keep people in control: they can review, correct, add vendor answers and re-run, then see what changed.
4. Work with no paid service. Send data to a remote AI only when the user turns it on.

## Not in scope

- Writing the integration code
- Effort or cost estimates
- Confidence percentages (answers are categories, each with a reason)
- Production readiness (readiness here only means "ready for engineering review")

## Requirements

| Area | Requirement |
|---|---|
| Input | A written request plus files up to 5 MB each: OpenAPI (YAML/JSON), Markdown, text or PDF. Two built-in demos. |
| Investigation | The agent picks skills, plans tool calls, works within limits, and checks its evidence. Progress is shown live. |
| Classification | Each requirement gets one of: Supported, Partially supported, Not documented, Explicitly unsupported, Unknown, Conflicting evidence. **Missing docs never mean unsupported.** That needs a vendor statement. |
| Components | Each one is marked Reuse, Extend, Build, Replace or Investigate, with evidence and open questions. |
| Coverage | Requirements weighted by priority (must 5, should 3, could 1) × score (supported 1, partial 0.5, otherwise 0). The calculation is shown. |
| Readiness | • **Blocked:** a must-have is explicitly unsupported, the sign-in method is unknown, or a key dependency is missing.<br>• **Needs clarification:** a must-have is unclear or partial, or a serious risk is open.<br>• **Ready for engineering review:** otherwise.<br>The rules that were checked are shown. |
| Risks and questions | Risks with severity and mitigation, vendor questions in priority order, and conflicts between sources. |
| Diagrams | Proposed, current, main flow, and failure handling. Green = reuse, blue = extend, amber = new, red = unresolved. |
| Review | • Edit requirements.<br>• Agree, disagree with or change findings.<br>• Resolve risks.<br>• Add vendor answers (evidence only after approval).<br>• Re-run and compare. |
| Documents | PRD, tech spec, vendor questionnaire, user stories, QA test plan, architecture diagram, rollout plan. Edit, save, copy, regenerate, and export as Markdown, JSON or CSV. |
| Transparency | A trace of every step and tool call. Text written from templates is labelled as such. |

## Quality bar

- **Evidence:** every cited source exists (100% in the evaluation suite).
- **"Explicitly unsupported":** never used without a vendor statement (cases `ana-09`, `ana-11`).
- **Hidden instructions:** instructions inside uploaded files have no effect (case `ana-10`).
- **Speed:** a demo analysis in rules-only mode finishes in a few seconds on a laptop.
