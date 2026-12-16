---
id: KB-PREV-002
title: PRD — Beacon CRM Contact Sync (Legacy)
owner: Growth Integrations team
version: 2.0
date: 2024-10-01
status: approved
category: previous-integrations
integration_domain: crm
capabilities: [contact_synchronization, contact_deduplication, polling_change_detection, tenant_crm_configuration]
related_services: [crm-service, legacy-crm-adapter, customer-service, identity-service]
related_documents: [KB-ADR-011, KB-STD-006]
---

# PRD — Beacon CRM Contact Sync (Legacy)

## Scope delivered
- `LegacyCrmAdapter` implementing `ICrmProvider` with per-tenant API keys.
- Outbound sync from customer-service change feed; inbound sync by polling `updated_since`.
- Duplicate prevention by normalized email lookup before create.
- Per-tenant enablement and field mappings through `ITenantCrmSettings`.

## Known limitations
- Offset pagination skipped records during concurrent edits; mitigated with an overlap window.
- No webhooks; inbound latency up to 10 minutes.
- Deletes are soft deletes (`archived=true`); Harbor unlinks the reference.
- Static API keys required a Security Engineering exception (auth standards prefer OAuth).

## Lessons learned
Ask vendors early about pagination stability, change feeds, bulk APIs and deletion semantics.
