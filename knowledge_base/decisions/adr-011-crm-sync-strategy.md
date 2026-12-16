---
id: KB-ADR-011
title: ADR-011 CRM Synchronisation Strategy
owner: Growth Integrations team
version: 1.2
date: 2026-01-22
status: approved
category: decisions
related_services: [crm-service, customer-service, identity-service]
related_documents: [KB-PREV-002, KB-ADR-007]
---

# ADR-011 CRM Synchronisation Strategy

## Decision
- Harbor customer-service is authoritative for identity fields (email, legal name, phone).
- The CRM is authoritative for sales fields (owner, lifecycle stage).
- Contacts are matched by normalized email before creation to prevent duplicates; the CRM
  record id is stored as an external reference on the customer.
- Inbound sync uses a per-tenant cursor stored by `ISyncCursorStore`. Providers that only offer
  timestamps require an overlap window and idempotent upserts.
- CRM-only contacts are not imported into Harbor.
- Deletions in the CRM never hard-delete Harbor customers; they unlink the external reference.
- CRM configuration (enabled provider, field mappings, direction) is per tenant.

## Consequences
New CRM vendors implement `ICrmProvider` and reuse ContactSynchronizationService.
