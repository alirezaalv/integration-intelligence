---
id: KB-STD-002
title: Error Handling Standards
owner: Architecture Review Board
version: 1.6
date: 2025-11-19
status: approved
category: standards
related_services: [payment-service, crm-service]
related_documents: [KB-STD-001, KB-STD-005]
---

# Error Handling Standards

## Requirements
- Adapters translate vendor errors into Harbor error codes; vendor messages are never shown to
  customers verbatim.
- Retries: only idempotent operations, or operations protected by a vendor idempotency key, may be
  retried automatically. Use exponential backoff with jitter, max 3 attempts.
- `429 Too Many Requests` must honour `Retry-After` when provided. If the vendor does not
  document rate limits, the adapter must use a conservative client-side limiter and the gap is a
  launch risk.
- Timeouts on mutating calls are treated as **unknown outcome**: reconcile by querying the
  resource before retrying.
- Partial failures in batch operations must be reported per item.
