# Integration Intelligence

**Can we integrate this vendor, and what would it take?** This open-source tool helps answer that.

1. You describe the integration and attach the vendor's API documentation.
2. An agent reads the vendor docs and your own platform: its code, service list and internal docs.
3. You get a report you can check, correct and re-run.

Every finding in the report links to the exact source it came from.

**Example (built-in payments demo):**
- **Requirements:** 6 found; cancelling a transfer is *Not documented* by the vendor.
- **Coverage:** 65%. Readiness: *Needs clarification*.
- **Next step:** 7 questions to send the vendor.
- **After the vendor answers:** add the answers and re-run. Coverage goes to 100%.

It runs on your machine, with no AI model and no API key needed.

> All demo data is made up: the "Harbor" platform, its internal docs, and the vendors Northstar Payments, Orbit CRM, Relay Messaging and Parcelly.

![Summary tab](docs/screenshots/02-summary.png)

| | |
|---|---|
| ![Requirements](docs/screenshots/03-requirements.png) | ![Build plan](docs/screenshots/05-build-plan.png) |
| ![What changed after re-running](docs/screenshots/10-reanalysis-diff.png) | ![Agent trace](docs/screenshots/07-trace.png) |

## Try it

You need [uv](https://docs.astral.sh/uv/), Node 20.9+ with [pnpm](https://pnpm.io), and [ripgrep](https://github.com/BurntSushi/ripgrep).

```bash
make setup   # install everything and index the internal docs (run once)
make dev     # start the app
```

Open http://localhost:3000 and pick a demo, or attach your own OpenAPI file. The [demo guide](docs/demo-guide.md) takes about five minutes.

[Ollama](https://ollama.com) is optional:
- `nomic-embed-text` gives better search;
- `llama3.2` turns on AI mode.

## What you get

| Section | What it tells you |
|---|---|
| **Requirements** | For each requirement, what the vendor docs say:<br>• **Supported**<br>• **Partially supported**<br>• **Not documented**<br>• **Explicitly unsupported** (only when the vendor says so)<br>• **Unknown**<br>• **Conflicting evidence**<br>Missing docs never count as "unsupported". |
| **Components** | Which of your existing services to reuse or extend, and what must be built new. |
| **Coverage** | How much of the requirement list the vendor documents.<br>Each requirement is weighted by priority: must 5, should 3, could 1.<br>It scores 1 if supported, 0.5 if partial, 0 otherwise.<br>The working is shown. |
| **Readiness** | One of three states, decided by fixed rules shown on screen:<br>• **Blocked:** a must-have is unsupported, sign-in method unknown, or a key dependency missing.<br>• **Needs clarification:** a must-have is unclear or partial, or a serious risk is open.<br>• **Ready for engineering review:** none of the above. |
| **Risks and questions** | What could go wrong, conflicting internal docs, and questions to send the vendor. |
| **Diagrams** | Current and proposed architecture, main flow, and failure handling. |
| **Documents** | PRD, tech spec, vendor questionnaire, user stories, QA test plan, architecture diagram and rollout plan, exportable as Markdown, JSON or CSV. |

The tool does not give effort estimates or confidence percentages.

## How it works

```mermaid
flowchart LR
  UI[Web app] --> API[Backend]
  API --> AG[Agent]
  AG -- MCP --> T[7 read-only tools]
  T --> CODE[platform code]
  T --> KB[internal docs]
  T --> DOCS[vendor docs]
```

| Step | What happens |
|---|---|
| 1. Understand | Work out what is being asked and list the requirements. |
| 2. Plan | Pick the relevant [skills](skills/), which decide which tools may be used. |
| 3. Investigate | Call the [tools](docs/mcp-tools.md), up to 5 rounds and 15 calls. |
| 4. Verify | Check that every cited source exists and supports the claim. |
| 5. Report | Build the sections above. |
| 6. Review | You can:<br>• agree, disagree with or change any finding;<br>• add vendor answers;<br>• re-run and see what changed. |

More: [architecture](docs/architecture.md) · [agent workflow](docs/agent-workflow.md) · [tools](docs/mcp-tools.md) · [search](docs/retrieval.md) · [evaluations](docs/evaluations.md) · [product requirements](docs/product-requirements.md)

## Modes

Set these in `.env`:

| Setting | Meaning |
|---|---|
| `ANALYSIS_MODE=deterministic` (default) | Rules only. Text written from templates is labelled that way. Nothing leaves your machine. |
| `ANALYSIS_MODE=ai`, `LLM_PROVIDER=ollama` | A local AI model also:<br>• helps find requirements;<br>• suggests extra tool calls (checked before they run);<br>• writes the summary (kept only if every source it cites is real). |
| `ANALYSIS_MODE=ai`, `LLM_PROVIDER=anthropic` | The same with Claude. Also needs `ANTHROPIC_API_KEY` and `ALLOW_REMOTE_LLM=true`. |
| `RETRIEVAL_MODE=hybrid` (default) or `lexical` | Hybrid search combines keyword and meaning-based search. It falls back to keyword search if Ollama isn't running, and tells you. |

## Results

`make eval` runs 27 test cases with known answers through the real agent. Details: [docs/evaluations.md](docs/evaluations.md).

| Run | Cases passed | Requirements classified correctly | Cited sources that exist |
|---|---|---|---|
| Rules only, hybrid search | 26 / 27 | 93.8% | 100% |
| Rules only, keyword search | 26 / 27 | 93.8% | 100% |
| AI mode (local llama3.2), 8 cases | 7 / 8 | 88.2% | 100% |

- **The failing case:** the system and a hand-written answer disagree on a judgment call.
- **Scale:** the data is small and made up, so treat these as regression checks, not benchmarks.
- **Tests:** 49 backend, 9 frontend and 3 browser tests pass. One more backend test is a known, documented failure.

## Commands

| Command | What it does |
|---|---|
| `make setup` | Install everything and index the internal docs |
| `make dev` | Start the app (backend :8000, frontend :3000) |
| `make demo` | Run both demos, then start the app |
| `make test` | Backend and frontend tests |
| `make test-e2e` | Browser tests |
| `make eval` | Evaluation suite |
| `make lint` | Code checks |
| `make reset-demo` | Delete local data and start fresh |
| `make secret-scan` | Check nothing secret would be committed |

More: `make ingest` / `make reindex` (update / rebuild the search index), `make retrieval-test` (search quality).

## Folders

```
backend/          API, agent, analysis rules, search, tests
mcp_server/       the 7 tools the agent can call
skills/           the 5 skills (when each applies, which tools it may use)
frontend/         web app and its tests
sample_platform/  made-up "Harbor" platform the agent investigates
knowledge_base/   20 made-up internal docs (standards, decisions, incidents)
vendor_examples/  vendor docs for the two demos
evaluations/      test cases, answers, runner, reports
scripts/          demo seeding, search test, secret scan
docs/             documentation and screenshots
```

## Safety

- **Untrusted content:** uploaded and retrieved text is treated as data. Instructions inside it are never followed.
- **Read-only tools:** the tools can only read, only inside allowed folders, and only for the current project. There is no shell access.
- **API keys** stay on the backend and never reach the browser. They are masked in logs.
- **Local data** (databases, uploads, indexes, `.env`) is never committed. `make secret-scan` checks this.

## Limits

- **New wording:** the rules were built on a small made-up dataset, so unfamiliar wording can be misread.
- **Evidence check:** "does this source support the claim?" is checked by word overlap, not real understanding.
- **Keyword-only search:** it misses one known short query that hybrid search finds.
- **Claude:** the Claude option has only been tested with a fake model (no API key was available).
- **Docker:** a `docker-compose.yml` is included, but the images have not been built and run yet.

## License

MIT. See [LICENSE](LICENSE).
