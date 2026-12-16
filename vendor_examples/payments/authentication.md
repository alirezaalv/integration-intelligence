# Northstar Payments — Authentication

## Overview
Northstar uses **OAuth 2.0 client credentials**. Each partner receives a client ID and client
secret per environment from the Northstar dashboard.

## Requesting a token
```
POST https://auth.northstar-payments.example/oauth/token
Content-Type: application/x-www-form-urlencoded

grant_type=client_credentials&client_id=...&client_secret=...&scope=transfers:write transfers:read accounts:read
```

The response contains an `access_token` and `expires_in` (seconds). Tokens are valid for
3600 seconds. Request a new token before expiry; there is no refresh token for this grant.

## Scopes
| Scope | Grants |
|---|---|
| `transfers:write` | Create transfers |
| `transfers:read` | Read and list transfers |
| `accounts:read` | List linked accounts and read balances |

## Required headers
Every API request must include:
- `Authorization: Bearer <access_token>`
- `X-Northstar-Request-Id: <uuid>` — used for tracing and support.

## Multiple customers
Partners operating on behalf of several businesses may request additional client credentials.
Contact your partner manager for details.

## Credential rotation
Client secrets can be rotated from the dashboard. Both the old and new secret remain valid for 24
hours after rotation.
