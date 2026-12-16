# Plan

The design plan, written before building and updated where the build turned out differently. Progress is tracked in [TASKS.md](TASKS.md). How things work now is described in [README.md](README.md) and [docs/](docs/).

## Goal

Build an open-source assistant that answers: "Can we integrate this vendor, and what would it take?" It must:
- **Show its sources:** every answer has evidence behind it.
- **Run locally:** it works without any paid service.
- **Stay correctable:** people can review it and fix it.
- **Never fake results:** no hard-coded answers.

## Main decisions

| Decision | Why |
|---|---|
| **One agent, one explicit graph** (LangGraph, 14 steps). Skills are instruction files that say when they apply and which tools they may use; they are not separate agents. | Easy to follow, test and trace. |
| **All reading goes through MCP tools.** Vendor docs, code, the service catalog and internal docs are only read through 7 read-only tools, over stdio. | Every action the agent takes is visible, typed and logged. |
| **Rules first, AI optional.** Parsing, search, classification and scoring are plain rules. An AI model, if turned on, only:<br>• helps find requirements;<br>• suggests extra tool calls;<br>• writes the summary.<br>It never skips the evidence checks. | Works with no API key, and results can be repeated. |
| **Local storage.** SQLite for data and keyword search, Chroma for meaning search, Ollama for embeddings. | No cloud services needed. |
| **Remote AI only on opt-in.** Data goes to Claude only when explicitly enabled. | Privacy by default. |
| **Missing docs ≠ unsupported.** "Explicitly unsupported" needs a vendor statement. | Avoids false negatives about vendors. |
| **No made-up numbers.** No effort estimates or confidence percentages. Readiness follows fixed rules. | Honest output. |

## Parts

| Part | Folder | Details |
|---|---|---|
| Web app | `frontend/` | Next.js 16, TanStack Query, shadcn/ui, Mermaid |
| Backend and agent | `backend/` | FastAPI, SQLAlchemy and Alembic, LangGraph |
| Tool server | `mcp_server/` | Official MCP Python SDK; see [docs/mcp-tools.md](docs/mcp-tools.md) |
| Skills | `skills/` | 5 `SKILL.md` files; see [docs/agent-workflow.md](docs/agent-workflow.md) |
| Demo data | `sample_platform/`, `knowledge_base/`, `vendor_examples/` | Made-up platform, 20 internal docs, 2 vendor packs with deliberate gaps |
| Evaluations | `evaluations/` | 27 cases with answers the tools can't read; see [docs/evaluations.md](docs/evaluations.md) |

## Milestones

1. Scaffold
2. Demo data
3. Parsing and search
4. Tool server
5. Agent
6. Analysis and review
7. API and web app
8. AI mode
9. Evaluations
10. Tests and docs

Status for each is in [TASKS.md](TASKS.md).

## How it is checked

- **Tests:** `make test` (backend and frontend), `make test-e2e` (browser).
- **Evaluations:** `make eval` runs the real workflow against hand-written answers.
- **Manual check:** a walk through the demo in a browser ([docs/demo-guide.md](docs/demo-guide.md)).
- **Secrets:** `make secret-scan` makes sure nothing secret or local is committed.
- **Honest reporting:** anything that could not be run is reported as unverified, not as working.
