# Northstar Payments — Responses to Partner Questions

Received from Northstar Partner Engineering.

1. **Idempotency.** Northstar supports an `Idempotency-Key` request header on `POST /transfers`.
   Keys are retained for 24 hours. A retry with the same key returns the original transfer.
2. **Cancellation.** Pending transfers can be cancelled with `POST /transfers/{transfer_id}/cancel`.
   Transfers in `processing` cannot be cancelled and return `409`. A cancelled transfer has status
   `cancelled`.
3. **Webhook retries.** Unacknowledged events are retried with exponential backoff for up to 72
   hours (maximum 15 attempts). Events can be replayed from the dashboard.
4. **Rate limits.** 100 requests per second per client credential; `POST /transfers` is limited
   to 20 requests per second.
5. **Certification turnaround.** Certification review takes 10 business days after submission.
6. **Customer references.** `customer_reference` accepts up to 64 characters and must be unique
   per partner account; we recommend an opaque identifier.
