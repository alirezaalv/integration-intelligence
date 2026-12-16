import { defineConfig, devices } from "@playwright/test";
import os from "node:os";
import path from "node:path";

// The journey runs against its own backend (port 8100, throwaway data directory) and a production build of the
// frontend (port 3100), so it never touches the development database.
const root = path.resolve(__dirname, "..");
const dataDir = path.join(os.tmpdir(), `ii-e2e-${process.pid}`);
const backendEnv = `DATA_DIR=${dataDir} RETRIEVAL_MODE=lexical ANALYSIS_MODE=deterministic CORS_ORIGINS='["http://127.0.0.1:3100","http://localhost:3100"]' PYTHONPATH=${root}/backend:${root}`;

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:3100", trace: "retain-on-failure", viewport: { width: 1440, height: 900 } },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    {
      command: `cd ${root}/backend && env ${backendEnv} .venv/bin/python -m app.retrieval.ingest && env ${backendEnv} .venv/bin/uvicorn app.main:app --port 8100`,
      url: "http://127.0.0.1:8100/api/health",
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: "pnpm build && pnpm start -p 3100",
      env: { NEXT_PUBLIC_API_URL: "http://127.0.0.1:8100" },
      url: "http://127.0.0.1:3100",
      timeout: 240_000,
      reuseExistingServer: false,
    },
  ],
});
