---
id: KB-STD-003
title: Webhook Processing Standards
owner: Payments Platform team
version: 2.0
date: 2026-02-27
status: approved
category: standards
related_services: [atlas-payments-adapter, notification-service, payment-service, crm-service]
related_documents: [KB-ARCH-002, KB-STD-004, KB-INC-014]
---

# Webhook Processing Standards

## Requirements
1. **Verify signatures** (HMAC-SHA256 or asymmetric) and reject events older than 5 minutes.
2. **Acknowledge fast**: return 2xx within 5 seconds and process asynchronously.
3. **Deduplicate** by vendor event id (`IWebhookEventLog`). Vendors redeliver.
4. **Tolerate out-of-order delivery**: apply state through the domain state machine, which ignores
   invalid transitions.
5. **Know the retry contract**: before launch the vendor must document retry count, backoff
   schedule, maximum retry window and whether events can be replayed manually. Without it,
   Harbor must run a reconciliation job that polls status for non-terminal records.
6. **Resolve tenant** before processing (see Multi-Tenant Isolation Guidelines).

## Reference implementation
`integrations/atlas-payments/AtlasWebhookHandler.cs`.
