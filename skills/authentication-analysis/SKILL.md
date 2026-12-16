---
name: authentication-analysis
description: Assess vendor authentication (grant types, scopes, token lifecycle, tenant isolation) against internal security standards and identity services.
triggers:
  intents: [new_integration]   # the only intent that runs a full analysis today
  document_kinds: [openapi, vendor_doc]
allowed_tools: [search_knowledge_base, get_service_catalog, search_codebase]
# tool_plan: discovery steps run exactly as written. Later-phase steps need discovery results,
# so app/agent/planner.py builds their final arguments; the entries here document them.
tool_plan:
  - tool: search_knowledge_base
    args: { query: "vendor authentication standards {auth_flow} token lifecycle scopes credential storage tenant", category: "authentication", top_k: 4 }
    phase: investigation
  - tool: search_codebase
    args: { query: "GetVendorCredentialAsync|GetExternalReferenceAsync", allowed_repository_id: "harbor-platform", max_results: 12 }
    phase: investigation
    merge_into: architecture-discovery
analyzers: [authentication_assessment]
---

# Authentication analysis

**Goal:** work out how the platform will sign in to the vendor, how each customer's credentials stay separate, and what needs a security review.

**Runs when:** vendor documents are attached.

**Tools:** `search_knowledge_base`, `get_service_catalog`, `search_codebase`.

## Steps
1. Read the security schemes from the OpenAPI file: grant type, token URL, scopes.
2. Check the vendor's auth guide for token lifetime, refresh, rotation and multi-customer setup.
3. Find the platform's authentication and tenant-isolation standards.
4. Confirm the identity service can store credentials per tenant.

## Rules
- OAuth client credentials or authorization code, with documented token lifetimes: **compliant**.
- Unclear tenant isolation ("contact your partner manager"): **needs clarification** and a security review.
- Static API keys: **security review required**.

## Evidence
Cite the vendor security scheme (`openapi:`), the vendor auth section (`doc:`) and the platform standard (`kb:`).

## Output
`authentication_assessment`: method, scopes, token lifetime, tenant isolation, gaps, and whether a security review is needed.

## If something fails
If no sign-in method is documented, record the gap "No authentication scheme documented". The readiness state then becomes **Blocked**.

## Example
The vendor uses OAuth client credentials with 1-hour tokens, but only says "extra credentials" for multiple customers. Tenant isolation becomes an open question.
