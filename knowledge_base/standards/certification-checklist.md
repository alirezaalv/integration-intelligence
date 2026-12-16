---
id: KB-PROC-002
title: Integration Certification Checklist
owner: Integration Program Office
version: 1.5
date: 2026-04-18
status: approved
category: standards
related_services: [payment-service, crm-service]
related_documents: [KB-PROC-001, KB-STD-005]
---

# Integration Certification Checklist

## Harbor-side certification
- Contract tests against the vendor sandbox for every mapped operation.
- Duplicate request test (same idempotency key twice) and timeout reconciliation test.
- Webhook signature, duplicate delivery and out-of-order delivery tests.
- Cross-tenant isolation test.
- Load test at 2x expected peak while respecting documented rate limits.

## Vendor-side certification
Many vendors require a certification review before production credentials are issued. The PRD
must record the vendor's certification steps and expected turnaround; if turnaround is unknown,
the launch date is at risk and must be flagged.
