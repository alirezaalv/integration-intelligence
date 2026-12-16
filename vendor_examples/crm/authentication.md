# Orbit CRM — Authentication

Orbit uses **OAuth 2.0 authorization code**. Each Orbit workspace administrator authorises your
application, which yields an access token and a refresh token scoped to that workspace.

## Flow
1. Redirect the administrator to `https://app.orbitcrm.example/oauth/authorize` with `client_id`,
   `redirect_uri`, `scope` and `state`.
2. Exchange the returned `code` at `https://api.orbitcrm.example/oauth/token`.
3. Access tokens expire after 1 hour. Use the refresh token to obtain a new access token.

## Scopes
- `contacts.read` — read contacts and changes
- `contacts.write` — create, update and delete contacts
- `webhooks.manage` — manage webhook subscriptions

## Workspaces
Tokens are bound to one workspace. Applications serving several organisations must store one token
pair per workspace.
