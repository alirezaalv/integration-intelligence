---
id: KB-PREV-001
title: PRD — Atlas Payments Integration
owner: Payments Platform team
version: 1.4
date: 2025-04-09
status: approved
category: previous-integrations
integration_domain: payments
capabilities: [transfer_initiation, transfer_status, transfer_cancellation, webhooks, provider_idempotency, oauth_client_credentials]
related_services: [payment-service, atlas-payments-adapter, notification-service, identity-service]
related_documents: [KB-ADR-007, KB-STD-003, KB-STD-004]
---

# PRD — Atlas Payments Integration

## Problem
Tenants needed domestic account-to-account transfers. Atlas Payments was selected as the first
provider under the adapter pattern.

## Scope delivered
- `AtlasPaymentAdapter` implementing `IPaymentProvider` (initiate, status, cancel).
- `AtlasWebhookHandler` with HMAC signature verification, event-id deduplication and out-of-order
  tolerance through the transfer state machine.
- Status mapping: created→Pending, submitted/in_transit→Processing, paid→Completed,
  rejected→Failed, cancelled→Cancelled, reversed→Returned.
- OAuth 2.0 client credentials per tenant via identity-service.
- Completion notifications reused from notification-service with no changes.

## Lessons learned
- Vendor certification took 15 business days and was the critical path; ask for turnaround first.
- Atlas idempotency keys (48h) were confirmed in writing before build; this avoided the issue seen
  in INC-2025-014 with the previous vendor.
- Missing webhook retry documentation delayed launch by one week; a reconciliation job was added.

## Reusable assets
IPaymentProvider, TransferService, IdempotencyService, AtlasWebhookHandler pattern,
notification templates `transfer.*`.
