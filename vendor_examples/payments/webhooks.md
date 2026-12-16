# Northstar Payments — Webhooks

## Events
Northstar sends a `transfer.updated` event whenever a transfer changes status. The payload includes
the full transfer object and `previous_status`.

## Endpoint configuration
Register one HTTPS endpoint per environment in the dashboard. Endpoints must respond with a 2xx
status code to acknowledge receipt.

## Signatures
Each request includes a `Northstar-Signature` header containing an HMAC-SHA256 signature of the raw
request body computed with your webhook signing secret. Compare signatures using a constant-time
comparison.

## Delivery
If your endpoint does not acknowledge an event, Northstar will attempt redelivery. Events may be
delivered more than once, so use the event `id` to detect duplicates.

Ordering of events is not guaranteed.

## Testing
Use the sandbox dashboard to send test events to your endpoint.
