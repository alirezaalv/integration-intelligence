---
id: KB-ARCH-001
title: Harbor Platform Architecture Overview
owner: Architecture Review Board
version: 4.2
date: 2026-08-14
status: approved
category: architecture
related_services: [payment-service, identity-service, notification-service, customer-service, crm-service]
related_documents: [KB-ARCH-002, KB-ARCH-003, KB-ADR-007, KB-SEC-002]
---

# Harbor Platform Architecture Overview

## Summary
Harbor Platform is a multi-tenant B2B SaaS platform. Business capabilities are delivered by
domain services that communicate synchronously over internal REST APIs and asynchronously over
Kafka topics. External vendors are never called directly from domain logic; each vendor is
wrapped by an adapter that implements a domain-owned provider interface (see ADR-007).

## Domain services
| Service | Responsibility | Key interface |
|---|---|---|
| payment-service | Transfer orchestration, transfer state machine, internal idempotency | IPaymentProvider |
| identity-service | Tenants, scopes, external identity mapping, vendor credential vault | ICredentialVault |
| notification-service | Customer notifications driven by domain events | IChannelSender |
| customer-service | Customer profile system of record and change feed | ICustomerRepository |
| crm-service | Contact synchronisation with external CRMs | ICrmProvider |

## Integration boundaries
- Vendor adapters live under `integrations/<vendor>/` and are owned by the domain team.
- Vendor credentials are tenant-scoped and stored by identity-service. There is no
  platform-wide vendor credential.
- Inbound vendor webhooks terminate at the adapter's webhook handler, are verified, deduplicated
  and converted into domain state changes.
- Domain events (for example `payments.transfer.status-changed`) are the only way other services
  learn about vendor outcomes.

## Decisions
- Domain services must not import vendor SDKs.
- New vendors are added by implementing the provider interface and registering the adapter.
- Cross-domain notifications use events, not direct service calls.

## Requirements
- Every new integration must document its dependency on identity-service for credentials.
- Every integration must emit the standard metrics in the Monitoring and Observability Guidelines.
