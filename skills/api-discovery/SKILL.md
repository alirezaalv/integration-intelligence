---
name: api-discovery
description: Parse vendor API documentation into a normalized capability inventory (operations, schemas, auth, pagination, versioning, async behaviour, webhooks).
triggers:
  intents: [new_integration]   # the only intent that runs a full analysis today
  document_kinds: [openapi, vendor_doc]
allowed_tools: [parse_openapi, parse_document, validate_evidence]
# tool_plan: discovery steps run exactly as written. Later-phase steps need discovery results,
# so app/agent/planner.py builds their final arguments; the entries here document them.
tool_plan:
  - tool: parse_openapi
    for_each: openapi_document
    phase: discovery
  - tool: parse_document
    for_each: vendor_text_document
    phase: discovery
analyzers: [vendor_inventory, documentation_gaps]
---

# API discovery

**Goal:** list exactly what the vendor's API can do, with a source for each item.

**Runs when:** vendor documents are attached.

**Tools:** `parse_openapi`, `parse_document`, `validate_evidence`.

## Steps
1. Read each OpenAPI file and record every operation: method, path, parameters, required headers, request and response bodies, status codes and security.
2. Record webhooks and callbacks as things the vendor sends to us.
3. Note how the API handles paging, versioning, rate limits (`429`, `Retry-After`) and long-running work (`202`, status fields).
4. Read every text document into sections, keeping headings and line numbers.
5. Flag vague wording ("may", "contact your partner manager", "will attempt") as a documentation gap, not as a limitation.

## Rules
- Something counts as a vendor capability only if the API contract has it, or a vendor document says it plainly.
- A missing endpoint means **not documented**, never **unsupported**.

## Evidence
Each capability cites an `openapi:` pointer or a `doc:` line range.

## Output
`vendor_capabilities`, `api_metadata`, `documentation_gaps`.

## If something fails
If an OpenAPI file is invalid, keep what could be read, add a warning and continue with the other documents.

## Example
From a payments vendor's `openapi.yaml` and `webhooks.md`: `POST /transfers`, `GET /transfers/{transfer_id}` and the `transfer.updated` webhook are found. The retry schedule is flagged as not documented.
