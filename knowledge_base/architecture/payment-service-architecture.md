---
id: KB-ARCH-002
title: Payment Service Architecture
owner: Payments Platform team
version: 3.0
date: 2026-07-02
status: approved
category: architecture
related_services: [payment-service, atlas-payments-adapter, notification-service, identity-service]
related_documents: [KB-ADR-007, KB-STD-004, KB-INC-014, KB-PREV-001]
---

# Payment Service Architecture

## Components
- **TransferService** orchestrates transfers. It owns the transfer record, enforces the
  `TransferStateMachine`, and calls the provider adapter resolved from `ProviderRegistry`.
- **IPaymentProvider** is the adapter contract: `InitiateTransferAsync`, `GetTransferStatusAsync`,
  `CancelTransferAsync`, `ListAccountsAsync` and `MapStatus`. Adapters declare
  `ProviderCapabilities` (Initiate, StatusLookup, Cancel, Webhooks, ProviderIdempotency,
  MultiInstitution).
- **IdempotencyService** provides internal duplicate-request protection with a 24 hour retention
  window per tenant. It was introduced after INC-2025-014.
- **TransferController** exposes `POST /v1/transfers`, `GET /v1/transfers/{id}` and
  `POST /v1/transfers/{id}/cancel`.

## Transfer state machine
`Pending → Processing → Completed → Returned`, with `Failed` and `Cancelled` as terminal states.
Cancellation is only allowed from `Pending` or `Processing`. Transitions that are not allowed are
ignored, which makes the service tolerant of out-of-order webhooks.

## Adding a payment provider
1. Implement `IPaymentProvider` in `integrations/<vendor>/`.
2. Implement `MapStatus` covering every vendor status; unknown statuses map to `Processing` and alert.
3. Declare capabilities honestly. If the vendor cannot cancel, omit `Cancel`; TransferService
   then returns `422 Provider does not support cancellation`.
4. If the vendor supports provider-side idempotency, declare `ProviderIdempotency` and forward the
   derived key. If it does not, the adapter must never retry a POST blindly after a timeout; it
   must reconcile by querying status first.
5. Implement a webhook handler following the Webhook Processing Standards.
6. Complete the Vendor Onboarding Checklist and the Certification Checklist.

## Status events
Every applied state change publishes `payments.transfer.status-changed`. notification-service
consumes it to send `transfer.completed`, `transfer.failed`, `transfer.cancelled` and
`transfer.returned` notifications.
