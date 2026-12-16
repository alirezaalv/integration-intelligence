# Orbit CRM — Responses to Integration Questions

1. **Pagination.** `page` is an opaque cursor; pass the value of `next`. Cursors are stable under
   concurrent writes and expire after 15 minutes.
2. **Bulk updates.** `POST /contacts/batch` accepts up to 100 contacts per request (upsert by email).
3. **Deletion.** `DELETE /contacts/{id}` is a soft delete; contacts are purged after 30 days.
4. **Webhook retries.** Failed deliveries are retried 8 times over 24 hours.
5. **Identity mapping.** `external_id` is unique per workspace and can be used for lookups with
   `GET /contacts?external_id=`.
