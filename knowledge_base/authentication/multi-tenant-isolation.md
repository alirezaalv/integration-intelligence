---
id: KB-SEC-002
title: Multi-Tenant Isolation Guidelines
owner: Security Engineering
version: 2.4
date: 2026-04-11
status: approved
category: authentication
related_services: [identity-service, payment-service, crm-service]
related_documents: [KB-SEC-001, KB-ARCH-001]
---

# Multi-Tenant Isolation Guidelines

## Requirements
1. Every vendor call is made with the calling tenant's credential. Shared credentials are not
   allowed (the v1 provider pattern that used them is deprecated).
2. External identifiers sent to vendors must be opaque and generated per (tenant, vendor) by
   identity-service `GetExternalReferenceAsync`. Harbor customer ids must never be sent to vendors.
3. Webhook handlers must resolve the tenant from the event (account id or signed metadata) before
   touching data, and must reject events that cannot be attributed to exactly one tenant.
4. Caches, idempotency keys and sync cursors are partitioned by tenant.
5. Integration test plans must include a cross-tenant access test.

## Vendor questions to ask
- Does the vendor isolate data per Harbor tenant (sub-accounts, separate OAuth clients)?
- How are webhook events attributed to a tenant?
