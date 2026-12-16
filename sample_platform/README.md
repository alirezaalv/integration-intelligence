# Harbor Platform (made up)

A **made-up** multi-tenant platform for the agent to investigate. The C# and TypeScript files show real interfaces, models and logic, but the project files needed to build and run them are left out on purpose.

The agent reads this folder only through the read-only `search_codebase` and `get_service_catalog` tools. Nothing here is run.

| Path | What it shows |
|---|---|
| `services/payment-service` | Transfers through any provider (`IPaymentProvider`, `TransferService`, idempotency) |
| `services/identity-service` | Tenants, external identities, permission checks |
| `services/notification-service` | Customer notifications triggered by events |
| `services/customer-service` | Customer profiles and external references |
| `services/crm-service` | Contact sync through `ICrmProvider` |
| `integrations/atlas-payments` | An existing payment vendor adapter and webhook handler |
| `integrations/legacy-crm` | An existing CRM vendor adapter |
| `frontend` | TypeScript transfer screen and service |
| `contracts` | Internal OpenAPI contracts |
| `service-catalog.json` | Owners, capabilities, dependencies and tech stack of each service |
