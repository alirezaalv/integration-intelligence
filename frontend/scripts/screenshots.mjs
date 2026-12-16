// Captures documentation screenshots from the running app (make dev + seeded demo projects).
// It adds a clarification and a second run to the payments demo project.
// Usage: node scripts/screenshots.mjs  [APP_URL=http://localhost:3000 API_URL=http://localhost:8000]
import { chromium } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const APP = process.env.APP_URL ?? "http://localhost:3000";
const API = process.env.API_URL ?? "http://localhost:8000";
const out = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../docs/screenshots");
const shot = (page, name) => page.screenshot({ path: path.join(out, `${name}.png`) });

const projects = await (await fetch(`${API}/api/projects`)).json();
const pay = projects.find((p) => p.scenario === "payments");
if (!pay) throw new Error("Seed the demo first: python scripts/seed_demo.py");

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });

await page.goto(APP);
await page.getByRole("heading", { name: "What would you like to integrate?" }).waitFor();
await shot(page, "01-new-analysis");

await page.goto(`${APP}/projects/${pay.id}`);
await page.getByRole("tab", { name: "Summary" }).waitFor();
await page.waitForTimeout(500);
await shot(page, "02-summary");

await page.getByRole("tab", { name: "Requirements" }).click();
await page.waitForTimeout(300);
await shot(page, "03-requirements");

await page.locator('[data-testid^="mapping-REQ-"]', { hasText: "initiate a transfer" }).getByRole("button", { name: /sources/ }).click();
await page.getByRole("dialog").waitFor();
await page.waitForTimeout(400);
await shot(page, "04-evidence-drawer");
await page.keyboard.press("Escape");

await page.getByRole("tab", { name: "Build plan" }).click();
await page.locator(".mermaid-host svg").waitFor();
await page.waitForTimeout(500);
await shot(page, "05-build-plan");

await page.getByRole("tab", { name: "Questions & risks" }).click();
await page.waitForTimeout(300);
await shot(page, "06-questions-risks");

await page.getByRole("button", { name: "Trace" }).click();
await page.getByRole("dialog").waitFor();
await page.waitForTimeout(400);
await shot(page, "07-trace");
await page.keyboard.press("Escape");

await page.getByRole("tab", { name: "Export" }).click();
await page.getByText("Product requirements document").first().click();
await page.getByText(/^PRD:/).waitFor();
await page.waitForTimeout(300);
await shot(page, "08-export");

// Clarification → approval → reanalysis → diff
await page.getByRole("button", { name: "Add clarification" }).click();
await page.getByRole("button", { name: "Load the demo vendor's sample response" }).click();
await page.waitForTimeout(300);
await shot(page, "09-clarification");
await page.getByRole("button", { name: "Submit for review" }).click();
await page.getByRole("button", { name: "Approve as evidence" }).click();
await page.getByRole("button", { name: "Reanalyze" }).click();
await page.getByRole("combobox", { name: "Select run" }).filter({ hasText: "Run 2 · completed" }).waitFor({ timeout: 90_000 });
await page.getByRole("tab", { name: "Summary" }).click();
await page.getByText("What changed since the previous run").waitFor();
await page.waitForTimeout(500);
await shot(page, "10-reanalysis-diff");

await page.goto(`${APP}/knowledge`);
await page.getByLabel("Search query").fill("idempotency for payment retries after timeouts");
await page.getByRole("button", { name: "Search" }).click();
await page.getByText("KB-STD-004").first().waitFor();
await page.waitForTimeout(300);
await shot(page, "11-knowledge-base");

await page.goto(`${APP}/evaluations`);
await page.locator('a[aria-current="page"]', { hasText: "Evaluations" }).waitFor();
await page.waitForTimeout(800);
await shot(page, "12-evaluations");

await page.goto(`${APP}/settings`);
await page.waitForTimeout(800);
await shot(page, "13-settings");

await browser.close();
console.log(`screenshots written to ${out}`);
