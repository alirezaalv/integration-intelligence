# Architecture

Four parts, all running on your machine.

```mermaid
flowchart LR
  UI["Web app<br/>(Next.js)"] -- "REST + live events" --> API["Backend<br/>(FastAPI)"]
  API --> AG["Agent<br/>(LangGraph)"]
  AG -- "MCP over stdio" --> MCP["Tool server<br/>(7 read-only tools)"]
  MCP --> CODE["sample_platform/"]
  MCP --> IDX["Search index"]
  MCP --> UP["Uploaded files"]
  API --> DB[("SQLite database")]
  AG -. "only if you turn it on" .-> LLM["Claude or Ollama"]
```

| Part | Folder | What it does |
|---|---|---|
| Web app | `frontend/` | Screens:<br>• new analysis<br>• live progress<br>• report with 5 tabs<br>• evidence and trace panels<br>• Settings: knowledge base, evaluations and configuration (one page, three tabs)<br>The only setting it has is the backend URL; it holds no secrets. |
| Backend | `backend/app/api.py` | HTTP endpoints for:<br>• projects and files<br>• runs<br>• reviews and vendor answers<br>• documents to export<br>• search and evaluations<br>Checks every upload's type, size and name. |
| Run manager | `backend/app/services/runs.py` | Runs each analysis in the background:<br>• saves every event and streams it to the browser;<br>• stops a duplicate run from starting twice;<br>• computes what changed since the previous run. |
| Agent | `backend/app/agent/` | The step-by-step workflow ([agent-workflow.md](agent-workflow.md)), skills and planner. |
| Tool server | `mcp_server/` | Seven read-only tools ([mcp-tools.md](mcp-tools.md)). A fresh copy starts for each run and can only see that run's project. |
| Analysis | `backend/app/analysis/` | Plain rules that build the report:<br>• requirements and classifications<br>• coverage and readiness<br>• risks and diagrams |
| Search | `backend/app/retrieval/` | Indexes the internal docs and searches them ([retrieval.md](retrieval.md)). |
| Exports | `backend/app/services/artifacts.py` | Turns the report into seven documents (Markdown, JSON or CSV). |

## What is stored

One SQLite database (`data/app.db`) holds:

| Data | Contents |
|---|---|
| Projects and files | Each analysis project and the files you uploaded |
| Runs | Each run's report, its events, and what changed from the previous run |
| Reviews | Where you agreed, disagreed or changed a finding, resolved risks, and requirement edits |
| Vendor answers | Pending until you approve them; once approved they become a source |
| Documents | Each generated document, plus your edits to it |
| Evaluations | Evaluation results |

The search index lives in `data/index.sqlite` and `data/chroma`.

## Safety boundaries

- **Files are data.** Uploaded and retrieved text is read and cited, never run or obeyed. Evaluation case `ana-10` checks this.
- **No shell.** Code search runs `ripgrep` directly, only inside allowed folders, and blocks `../` tricks, symlinks and huge files.
- **One project at a time.** The tool server refuses requests for any project except the current run's.
- **Remote AI is opt-in.** Files reach Claude only if all four are set:
  - `ANALYSIS_MODE=ai`
  - `LLM_PROVIDER=anthropic`
  - an API key
  - `ALLOW_REMOTE_LLM=true`
- **Hidden answers.** The demo vendor answers (`vendor-clarifications.md`) and the evaluation answers (`evaluations/expected_results/`) are outside everything the tools can read.
