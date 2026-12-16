# Agent workflow

The agent is a LangGraph graph with 14 steps (`backend/app/agent/orchestrator.py`). Each step reports when it starts and finishes. You see these events live in the app, and they are saved.

```mermaid
flowchart TD
  A[validate_input] -->|invalid| K
  A --> B[classify_intent]
  B -->|not a new integration| K
  B --> C[extract_requirements] --> D[select_skills] --> E[create_investigation_plan] --> F[discover_tools]
  F --> G[execute_tool_batch] --> H[assemble_context] --> I[evaluate_evidence] --> J{decide_next_action}
  J -->|need more, budget left| G
  J -->|enough, or budget used| K[generate_recommendation]
  K --> L[validate_output] --> M[persist_assessment] --> N[await_human_feedback]
```

| Step | What it does |
|---|---|
| `validate_input` | Checks there is a request to work on. If not, asks for more detail. |
| `classify_intent` | Decides what kind of request it is. Only **new integrations** get a full analysis. Other kinds (replacement, migration, comparison, troubleshooting, too vague) stop here with an explanation. |
| `extract_requirements` | Lists the requirements with a priority (must / should / could). Applies any edits you made earlier. In AI mode, the model's list is merged in. |
| `select_skills` | Picks the skills that apply (see below). |
| `create_investigation_plan` | Plans the first tool calls, each with a reason. |
| `discover_tools` | Asks the tool server which tools exist. |
| `execute_tool_batch` | Runs the planned calls in parallel, with timeouts and retries. Identical calls are run only once. |
| `assemble_context` | Turns tool results into numbered pieces of evidence. |
| `evaluate_evidence` | Drafts the report, sees what is still unknown, and plans the next round. Rounds go: discovery, then investigation, then follow-up, then verification. |
| `decide_next_action` | Repeats while there is useful work and budget left. One call is always kept for the final evidence check. |
| `generate_recommendation` | Builds the full report. In AI mode the model's summary is used only if every source it cites is real; otherwise the template summary is kept, and labelled as such. |
| `validate_output` | Checks the report's structure, and that every finding has evidence or is marked unverified. |
| `persist_assessment` | Saves the report and what changed since the last run. |
| `await_human_feedback` | Ends the run. Your reviews and approved vendor answers feed into the next run. |

## Skills

A skill is a file `skills/<name>/SKILL.md` with two parts:
- a settings block the code reads;
- plain instructions (in AI mode, the first 1,500 characters are given to the model).

| Skill | Used when | Tools it may call |
|---|---|---|
| `api-discovery` | Vendor documents are attached | `parse_openapi`, `parse_document`, `validate_evidence` |
| `architecture-discovery` | The request has a domain (payments, CRM, …) | `get_service_catalog`, `find_similar_integrations`, `search_knowledge_base`, `search_codebase` |
| `authentication-analysis` | Vendor documents are attached | `search_knowledge_base`, `get_service_catalog`, `search_codebase` |
| `gap-analysis` | Requirements were found | `search_knowledge_base`, `validate_evidence`, `search_codebase` |
| `integration-planning` | Always | `search_knowledge_base` |

The settings block has four keys:

| Key | Meaning |
|---|---|
| `triggers` | When the skill is used |
| `allowed_tools` | The only tools it may call |
| `tool_plan` | Its planned calls |
| `analyzers` | Which parts of the report it turns on |

First-round calls run exactly as written. Later calls depend on what the first round found, so `backend/app/agent/planner.py` fills in their details.

## Limits

Set in `.env`:

| Setting | Default | Meaning |
|---|---|---|
| `MAX_AGENT_ITERATIONS` | 5 | Rounds of tool calls |
| `MAX_TOOL_CALLS` | 15 | Total tool calls per run |
| `TOOL_TIMEOUT_SECONDS` | 30 | Time limit for one tool call |
| `ANALYSIS_TIMEOUT_SECONDS` | 300 | Time limit for the whole run |
| `MAX_TOOL_RETRIES` | 1 | Retries for a failed tool call |
| `MAX_CONTEXT_TOKENS` | 16000 | How much retrieved text is kept |
| `MAX_RETRIEVED_DOCUMENTS` | 8 | How many retrieved documents are kept |

If a limit stops planned calls, the run is marked **partial** and the trace lists what was skipped.

## Your review

- **Requirements:** edit, remove or add them. The next run uses your list.
- **Findings:** agree, disagree or change them. A change keeps the agent's original answer visible.
- **Risks:** mark resolved or reopen.
- **Vendor answers:** a pasted answer is *pending* until you approve it. Only then does it count as a source.
- **Re-run:** a new run is linked to the previous one. The Summary tab shows what changed:
  - coverage and readiness
  - classifications
  - gaps, questions, components and risks
  - new sources
