# Integration Intelligence — frontend

Next.js App Router UI. Start it with `make dev` from the repository root (or `pnpm dev` with the backend on :8000).

| Command | Does |
|---|---|
| `pnpm dev` | Development server on :3000 |
| `pnpm test` | Vitest component tests |
| `pnpm exec playwright test` | End-to-end journey (starts its own backend on :8100 and a production build on :3100) |
| `pnpm lint` / `pnpm exec tsc --noEmit` | ESLint / type check |
| `node scripts/screenshots.mjs` | Regenerate `docs/screenshots/` from a running app with seeded demo projects |

The only environment variable is `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). No secrets belong here.
