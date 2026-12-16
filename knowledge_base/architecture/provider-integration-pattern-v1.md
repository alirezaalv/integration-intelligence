---
id: KB-ARCH-900
title: Provider Integration Pattern v1 (Direct Vendor Calls)
owner: Payments Platform team
version: 1.0
date: 2023-03-10
status: deprecated
superseded_by: KB-ADR-007
category: architecture
related_services: [payment-service]
related_documents: [KB-ADR-007]
---

# Provider Integration Pattern v1 (Direct Vendor Calls)

> Deprecated. Superseded by ADR-007 Provider Adapter Pattern.

## Pattern
Payment vendors are called directly from `TransferService` using the vendor SDK. Each vendor gets
its own branch in TransferService keyed by provider name.

## Duplicate protection
Rely on the vendor's idempotency support. Harbor does not need its own idempotency store because
vendors deduplicate requests.

## Status updates
Poll vendor status every 60 seconds; webhooks are optional.

## Credentials
A single platform-wide vendor credential is shared by all tenants and stored in application
configuration.
