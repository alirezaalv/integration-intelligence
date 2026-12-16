---
id: KB-STD-007
title: API Versioning Policy
owner: Architecture Review Board
version: 1.4
date: 2025-09-30
status: approved
category: standards
related_services: [payment-service, customer-service, identity-service]
related_documents: [KB-STD-001]
---

# API Versioning Policy

## Requirements
- Harbor APIs use URI major versions (`/v1`). Breaking changes require a new major version and a
  6 month deprecation window.
- Vendor APIs: record the vendor's versioning scheme (URI, header or date-based) and pin the
  adapter to an explicit version. Unpinned "latest" vendor versions are not allowed.
- The vendor's deprecation notice period must be documented; less than 6 months is a risk.
