# Demo guide

About five minutes. All vendors, the "Harbor" platform and its internal docs are made up.

## Start

```bash
make setup   # once
make dev     # backend :8000, frontend :3000
```

Optional: `ollama pull nomic-embed-text` for better search. Without it, the app uses keyword search and says so.

## Walkthrough

| # | Where | What to look at |
|---|---|---|
| 1 | **New analysis** | Open http://localhost:3000 and pick **Northstar Payments integration**. The left panel shows progress while it runs. |
| 2 | **Summary** | • The verdict: readiness **Needs clarification**, coverage 65%<br>• What's holding it back, the recommended approach and next steps<br>• **How the score was worked out** shows the calculation and the readiness rules |
| 3 | **Requirements** | • Cancelling a transfer is **Not documented**, not "unsupported": the vendor has no cancel endpoint and no cancelled status.<br>• Preventing duplicate transfers is **Partially supported**: the vendor documents no idempotency key.<br>Click **sources** for the evidence, **Details** for what the platform already has, and **Review** to agree, disagree, change or edit a requirement. |
| 4 | **Questions & risks** | • The questions to send the vendor, with **Copy questions**<br>• Open risks, each with what to do<br>• An outdated internal doc (`KB-ARCH-900`) conflicts with the newer decision record (`KB-ADR-007`); the tool follows the newer one. |
| 5 | **Build plan** | The recommended plan in steps, which components to reuse, extend or build, and the diagram (proposed, current, main flow, failure views). Red boxes depend on things the vendor hasn't confirmed. |
| 6 | **Trace** | Click **Trace** in the left panel: every tool call with its inputs, time and result, plus the documents that were retrieved. |
| 7 | **Add clarification** | Click **Load the demo vendor's sample response**, then **Submit for review**. It only counts as evidence after **Approve as evidence**. |
| 8 | **Reanalyze** | Run 2 opens with **What changed**:<br>• coverage goes from 65% to 100%;<br>• six of the seven vendor questions are answered.<br>Readiness stays **Needs clarification** because the high-severity tenant-isolation risk is still open (its vendor question is still unanswered). Resolve the risk under **Questions & risks** and re-run: readiness becomes **Ready for engineering review**. |
| 9 | **Export** | Generate the PRD or QA test plan, edit and save it, then download it as Markdown, JSON or CSV. |
| 10 | **Your own vendor** | Start a new analysis with any OpenAPI file. The findings come from that file. |

The second demo, **Orbit CRM synchronisation**, covers a different area:
- syncing contacts;
- duplicates by email;
- change feeds and webhook retries;
- an old adapter to replace.

## Start over

```bash
make reset-demo   # deletes local data and re-indexes
```
