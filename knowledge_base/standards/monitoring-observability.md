---
id: KB-STD-005
title: Monitoring and Observability Guidelines
owner: Site Reliability Engineering
version: 1.9
date: 2026-09-08
status: approved
category: standards
related_services: [payment-service, crm-service, notification-service]
related_documents: [KB-STD-002, KB-STD-003]
---

# Monitoring and Observability Guidelines

## Required metrics per vendor integration
- `vendor_request_total{vendor,operation,status}` and latency histograms.
- `vendor_rate_limited_total{vendor}`.
- `webhook_received_total{vendor,type}`, `webhook_duplicate_total`, `webhook_signature_failures_total`.
- `transfer_status_transition_total{provider,from,to}` for payment providers.
- `sync_lag_seconds{tenant,provider}` for CRM providers.

## Alerts
- Error rate > 2% over 10 minutes.
- Non-terminal transfers older than the vendor's documented settlement window.
- Webhook signature failures > 0 for 5 minutes.

## Tracing and logs
Propagate `traceparent` to vendors when supported. Never log secrets, tokens or full account
numbers; redact with the shared logging filter.

## Rollout
New vendors launch behind a per-tenant feature flag, start with an internal pilot tenant and
expand only after a week without paging alerts.
