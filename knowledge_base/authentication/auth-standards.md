---
id: KB-SEC-001
title: Authentication and Authorization Standards
owner: Security Engineering
version: 3.1
date: 2026-06-30
status: approved
category: authentication
related_services: [identity-service]
related_documents: [KB-SEC-002, KB-STD-005]
---

# Authentication and Authorization Standards

## Vendor authentication
- **Machine-to-machine vendors** must use OAuth 2.0 client credentials or mTLS. Static API keys
  are accepted only with a documented rotation process and Security Engineering approval.
- **User-delegated vendors** (for example CRMs acting on a tenant's account) must use OAuth 2.0
  authorization code with PKCE. Refresh tokens are stored in the identity-service vault, never in
  application databases.
- Requested scopes must be the minimum needed. Every scope must be listed in the integration PRD.
- Token lifetimes, refresh behaviour and revocation endpoints must be documented by the vendor
  before engineering starts. Missing token lifecycle documentation is a security review item.

## Credential storage
All vendor secrets are tenant-scoped and stored in identity-service (`ICredentialVault`). Secrets
are referenced by `SecretRef`; they must never appear in logs, traces or error messages.

## Internal authorization
Harbor APIs use scopes such as `payments:read`, `payments:write`, `crm:sync`. The tenant is
derived from the `harbor:tenant` claim and enforced by `AuthorizationService`.

## Security review triggers
- A new authentication method, a new grant type or a vendor requesting broad scopes.
- Webhook endpoints without signature verification.
- Any vendor that cannot isolate data per tenant.
