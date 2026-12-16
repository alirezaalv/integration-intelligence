# Business Requirements — Northstar Payments Integration

## Goal
Offer tenants account-to-account transfers through Northstar Payments in addition to the existing
provider, to support more financial institutions.

## Requirements
1. MUST: Customers can initiate a transfer.
2. MUST: Customers can retrieve the status of a transfer.
3. MUST: Customers can cancel a pending transfer.
4. MUST: Prevent duplicate transfers.
5. SHOULD: Notify the customer when a transfer completes.
6. SHOULD: Support multiple financial institutions.

## Constraints
- Launch within six weeks.
- Reuse existing platform services wherever possible.
- Must comply with Harbor security and multi-tenant isolation standards.

## Success criteria
- Transfers through Northstar complete with the same customer experience as the existing provider.
- No duplicate transfers during pilot.
