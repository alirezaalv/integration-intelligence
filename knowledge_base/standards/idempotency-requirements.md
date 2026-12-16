---
id: KB-STD-004
title: Idempotency Requirements
owner: Payments Platform team
version: 2.1
date: 2025-06-05
status: approved
category: standards
related_services: [payment-service, web-transfer-ui]
related_documents: [KB-INC-014, KB-ADR-007, KB-STD-002]
---

# Idempotency Requirements

## Requirements
- Every mutating payment request carries an `Idempotency-Key` generated per user action.
- Harbor `IdempotencyService` stores (tenant, key, request hash) for **24 hours** and returns the
  original response on replay; a different body with the same key returns 409.
- When a vendor supports idempotency keys, the adapter forwards a derived key and the vendor's
  retention window must be **at least 24 hours** so both layers agree.
- When a vendor does **not** document idempotency, the vendor must be asked, and until confirmed
  the adapter must not retry POST requests after timeouts; it must reconcile by status lookup.
- Vendor idempotency behaviour is a **must-confirm** item in the Vendor Onboarding Checklist.

## Rationale
INC-2025-014: a vendor timeout followed by an automatic retry created duplicate payouts.
