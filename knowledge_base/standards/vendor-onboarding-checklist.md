---
id: KB-PROC-001
title: Vendor Onboarding Checklist
owner: Integration Program Office
version: 3.0
date: 2026-05-02
status: approved
category: standards
related_services: [payment-service, crm-service, identity-service]
related_documents: [KB-PROC-002, KB-STD-004, KB-STD-003, KB-SEC-001]
---

# Vendor Onboarding Checklist

## Must confirm before engineering commitment
- [ ] Authentication method, token lifetime, refresh and revocation.
- [ ] Tenant isolation model (sub-accounts or per-tenant credentials).
- [ ] Idempotency support for all mutating endpoints and retention window.
- [ ] Webhook signature scheme, retry schedule and replay support.
- [ ] Rate limits per endpoint and per credential, and `429` behaviour.
- [ ] Sandbox availability and parity with production.
- [ ] API versioning and deprecation policy.
- [ ] Certification steps and **turnaround time** (blocks launch date).
- [ ] Data retention and deletion semantics.
- [ ] Mapping of Harbor customer references to vendor identifiers.

## Commercial / operational
- [ ] Support SLA and escalation contacts.
- [ ] Status page and incident communication.
