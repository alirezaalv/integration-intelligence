---
id: KB-INC-014
title: INC-2025-014 Duplicate Payouts After Vendor Timeout
owner: Payments Platform team
version: 1.0
date: 2025-01-27
status: approved
category: incident-reports
severity: SEV-1
related_services: [payment-service]
related_documents: [KB-STD-004, KB-ADR-007, KB-STD-002]
---

# INC-2025-014 Duplicate Payouts After Vendor Timeout

## Summary
During a vendor latency spike, payment requests timed out after 30 seconds. The v1 integration
retried the POST automatically. The vendor had processed the original request and did not support
idempotency keys, so 212 transfers were paid twice across 9 tenants.

## Root causes
1. Automatic retry of a non-idempotent POST after a timeout (unknown outcome).
2. Reliance on assumed vendor deduplication that was never confirmed in writing.
3. No Harbor-side idempotency store.

## Corrective actions
- IdempotencyService (24h retention) for all mutating payment requests.
- Timeouts on mutating calls are reconciled via status lookup before any retry.
- Vendor idempotency behaviour became a must-confirm onboarding item.
- ADR-007 replaced direct vendor calls with adapters.
