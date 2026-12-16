# Tools

The agent can use seven tools, served by an MCP server (`mcp_server/server.py`, built with the official MCP Python SDK).

Every tool is **read-only**. For each analysis run:
1. the agent starts a fresh copy of the server, connected over stdio;
2. it asks the server which tools exist;
3. it calls them.

A tool never crashes a run. Problems come back as an `error` with a `code` and a `message`.

| Tool | What it does | Limits |
|---|---|---|
| `parse_openapi` | Reads a vendor OpenAPI file. Returns:<br>• operations, webhooks and sign-in schemes<br>• servers and warnings<br>Each item carries its own evidence id. | Only files in the current project.<br>Only references inside the same file are followed.<br>YAML is loaded safely. |
| `parse_document` | Splits a Markdown, text or PDF file into sections, with headings and line numbers. Flags signals such as limitations, rate limits, retries and idempotency. | Only files in the current project. |
| `search_codebase` | Searches the sample platform's code. Returns file, line, symbol and surrounding lines. | Only the `harbor-platform` folder.<br>No shell, no `../`, no symlinks.<br>At most 50 results and 12 context lines. |
| `search_knowledge_base` | Searches the internal docs and the project's uploads. Also returns:<br>• outdated docs that matched (`superseded_matches`);<br>• which search mode was used. | Only the current project.<br>At most 20 results. |
| `get_service_catalog` | Looks up internal services: owners, capabilities, interfaces, dependencies, status. | Reads `sample_platform/service-catalog.json` only. |
| `find_similar_integrations` | Finds past integrations in the same area, with lessons learned and reusable parts. | Internal docs only. |
| `validate_evidence` | For each evidence id: does it exist, and is it outdated?<br>For each claim, reports separately:<br>• are its sources real?<br>• does their text support it? | Looks the sources up itself; never trusts text passed in by the caller. |

To run the server on its own (for example with an MCP inspector):

```bash
PYTHONPATH=backend:. backend/.venv/bin/python -m mcp_server.server
```

Set `II_PROJECT_ID=prj_…` to limit it to one project, as the agent does.

## Evidence ids

Every finding cites one or more of these:

| Prefix | Example | Points to |
|---|---|---|
| `openapi:` | `openapi:doc_1a2b…#/paths/~1transfers/post` | A place inside an uploaded API contract |
| `doc:` | `doc:doc_1a2b…#L12-L18` | Lines in an uploaded document or approved vendor answer |
| `code:` | `code:harbor-platform:services/payment-service/IPaymentProvider.cs#L9` | A line of platform code |
| `kb:` | `kb:KB-ADR-007::2` | A passage in the internal docs |
| `catalog:` | `catalog:payment-service` | A service-catalog entry |

In the app, click **sources** on any finding to see the excerpt behind each id.
