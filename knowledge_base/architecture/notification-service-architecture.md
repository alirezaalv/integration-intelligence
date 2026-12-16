---
id: KB-ARCH-003
title: Notification Service Architecture
owner: Customer Engagement team
version: 2.1
date: 2026-05-20
status: approved
category: architecture
related_services: [notification-service, payment-service, crm-service]
related_documents: [KB-ARCH-001, KB-STD-003]
---

# Notification Service Architecture

## Purpose
notification-service sends customer notifications over email, SMS and in-app channels. Producers
never call it directly; they publish domain events and `EventConsumer` maps events to templates.

## Subscribed topics
- `payments.transfer.status-changed` → `transfer.completed`, `transfer.failed`,
  `transfer.cancelled`, `transfer.returned` (intermediate states are not customer-facing).
- `crm.contact.updated` → `profile.updated` (in-app only).

## Guarantees
- At-most-once delivery per deduplication key (`{transferId}:{status}` for payments), so duplicate
  or replayed events never notify a customer twice.
- Templates are tenant-specific and localised.

## Reuse guidance
New payment providers do not need notification changes: as long as the adapter drives the
transfer state machine, completion notifications are sent automatically. New templates are only
needed for new customer-facing states.
