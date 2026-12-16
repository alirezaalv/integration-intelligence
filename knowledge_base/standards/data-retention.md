---
id: KB-STD-006
title: Data Retention Guidelines
owner: Privacy Office
version: 1.3
date: 2026-01-15
status: approved
category: standards
related_services: [payment-service, customer-service, crm-service]
related_documents: [KB-SEC-002]
---

# Data Retention Guidelines

## Requirements
- Transfer records: 7 years (financial record keeping).
- Webhook payloads: 90 days, then delete raw payload and keep event id + outcome.
- Idempotency records: 24 hours (payments).
- CRM contact snapshots: not stored beyond the latest synchronised version.
- When a customer is deleted, external references are unlinked and vendors are asked to delete or
  anonymise their copy; the vendor's deletion semantics (hard vs soft delete) must be documented.
