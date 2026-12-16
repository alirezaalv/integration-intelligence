---
id: KB-STD-001
title: API Design Standards
owner: Architecture Review Board
version: 2.2
date: 2026-03-03
status: approved
category: standards
related_services: [payment-service, customer-service]
related_documents: [KB-STD-002, KB-STD-007]
---

# API Design Standards

## Requirements
- Resource-oriented REST paths, plural nouns, `kebab-case` segments.
- Mutating endpoints that create financial or customer records must accept an `Idempotency-Key`
  header (see Idempotency Requirements).
- Long-running operations return `202 Accepted` with a status resource; clients poll or receive
  events.
- List endpoints use cursor pagination (`cursor`, `limit`, `next_cursor`). Offset pagination is
  not allowed for data that changes during iteration.
- Errors use RFC 7807 problem details (see Error Handling Standards).
- Every API has an OpenAPI 3 contract checked into `contracts/`.

## Vendor API assessment
When assessing a vendor, document whether its API meets these standards. Gaps (for example
offset pagination or no idempotency) must be compensated in the adapter and called out as risks.
