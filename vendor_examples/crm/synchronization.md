# Orbit CRM — Keeping Contacts in Sync

## Recommended approach
1. Perform an initial load with `GET /contacts`, following `next` until it is empty.
2. Subscribe to `contact.created`, `contact.updated` and `contact.deleted` webhooks.
3. Periodically call `GET /changes?since=<timestamp>` to catch anything missed.

## Matching contacts
Email addresses are unique within a workspace; creating a contact with an existing email returns
`409`. You can store your own identifier in `external_id`.

## Large updates
For large data sets, use the CSV import in the Orbit dashboard.

## Webhooks
Webhook requests include an `Orbit-Signature` header (HMAC-SHA256 with the subscription's
`signing_secret`). Respond with 2xx to acknowledge.

## Deleted contacts
Deleted contacts appear in `/changes` with `change_type: deleted`.
