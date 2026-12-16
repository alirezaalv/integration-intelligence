---
id: KB-ADR-007
title: ADR-007 Provider Adapter Pattern
owner: Architecture Review Board
version: 2.0
date: 2025-02-18
status: approved
supersedes: KB-ARCH-900
category: decisions
related_services: [payment-service, crm-service, atlas-payments-adapter, legacy-crm-adapter]
related_documents: [KB-ARCH-900, KB-ARCH-002, KB-INC-014, KB-STD-004]
---

# ADR-007 Provider Adapter Pattern

## Status
Accepted (supersedes Provider Integration Pattern v1).

## Context
Direct vendor calls inside TransferService coupled domain logic to vendor SDKs, made each new
vendor a change to the core service, and relied entirely on vendor idempotency. INC-2025-014 showed
that vendor-side deduplication alone is not sufficient.

## Decision
1. Each domain defines a provider interface (`IPaymentProvider`, `ICrmProvider`).
2. Each vendor is integrated by a new adapter that implements that interface in
   `integrations/<vendor>/`. Domain services resolve adapters through a registry.
3. Harbor always applies its own idempotency (IdempotencyService) for mutating payment requests.
   Vendor idempotency is used in addition when available, never instead.
4. Webhooks are the primary status channel; polling is a reconciliation fallback.
5. Vendor credentials are tenant-scoped and owned by identity-service.

## Consequences
- New vendors are additive: build a new adapter, extend status mapping, reuse orchestration,
  identity and notifications.
- Adapters must declare capabilities so the domain can degrade gracefully (for example returning
  422 when a vendor cannot cancel).
