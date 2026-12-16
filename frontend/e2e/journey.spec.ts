import { expect, test } from "@playwright/test";
import path from "node:path";

test.describe.configure({ mode: "serial" });

test("payments demo: run, inspect, clarify, reanalyse, export", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "What would you like to integrate?" })).toBeVisible();

  // 1. start the demo; the real agent run streams progress
  await page.getByText("Northstar Payments integration").click();
  await page.waitForURL(/\/projects\/prj_/);
  // Live step list while running; a one-line summary once finished.
  await expect(page.getByText("Validating inputs").or(page.getByText(/^Finished ·/))).toBeVisible();
  await expect(page.getByRole("tab", { name: "Summary" })).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText("Written from a template (no AI model)")).toBeVisible();

  // 2. capability mapping shows the deliberate documentation gap, never "unsupported"
  await page.getByRole("tab", { name: "Requirements" }).click();
  const cancelRow = page.locator('[data-testid^="mapping-REQ-"]', { hasText: "cancel a pending transfer" });
  await expect(cancelRow.getByText("Not documented")).toBeVisible();

  // 3. evidence drawer resolves sources
  await page.locator('[data-testid^="mapping-REQ-"]', { hasText: "initiate a transfer" }).getByRole("button", { name: /sources/ }).click();
  await expect(page.getByRole("dialog").getByText(/openapi:/).first()).toBeVisible();
  await page.keyboard.press("Escape");

  // 4. architecture diagram renders via Mermaid
  await page.getByRole("tab", { name: "Build plan" }).click();
  await expect(page.locator(".mermaid-host svg")).toBeVisible();

  // 5. conflicts and risks
  await page.getByRole("tab", { name: "Questions & risks" }).click();
  await expect(page.getByText("Conflicting sources")).toBeVisible();
  await expect(page.getByText(/KB-ARCH-900 \(deprecated\)/)).toBeVisible();

  // 6. trace viewer lists the MCP tool calls
  await page.getByRole("button", { name: "Trace" }).click();
  await expect(page.getByRole("dialog").getByText("search_codebase").first()).toBeVisible();
  await page.keyboard.press("Escape");

  // 7. clarification: submit, approve, reanalyse, compare
  await page.getByRole("button", { name: "Add clarification" }).click();
  await page.getByRole("button", { name: "Load the demo vendor's sample response" }).click();
  await page.getByRole("button", { name: "Submit for review" }).click();
  await page.getByRole("button", { name: "Approve as evidence" }).click();
  await page.getByRole("button", { name: "Reanalyze" }).click();
  await expect(page.getByRole("combobox", { name: "Select run" })).toContainText("Run 2 · completed", { timeout: 90_000 });
  await page.getByRole("tab", { name: "Summary" }).click();
  await expect(page.getByText("What changed since the previous run")).toBeVisible();
  await page.getByRole("tab", { name: "Requirements" }).click();
  await expect(cancelRow.getByText("Supported", { exact: true })).toBeVisible();

  // 8. deliverables: generate, edit, export
  await page.getByRole("tab", { name: "Export" }).click();
  await page.getByText("QA test plan").click();
  await expect(page.getByText(/Generated (.* )?by template/).first()).toBeVisible();
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "MD" }).click()]);
  expect(download.suggestedFilename()).toMatch(/\.md$/);
});

test("uploading a new vendor API produces findings from that document", async ({ page }) => {
  await page.goto("/");
  await page.getByPlaceholder(/We want to integrate/).fill("We want to integrate Parcelly so customers can create shipments and track their delivery status.");
  await page.getByTestId("file-input").setInputFiles(path.join(__dirname, "fixtures", "parcelly-openapi.yaml"));
  await page.getByRole("button", { name: "Analyze" }).click();
  await page.waitForURL(/\/projects\/prj_/);
  await expect(page.getByRole("tab", { name: "Summary" })).toBeVisible({ timeout: 90_000 });
  await page.getByRole("tab", { name: "Requirements" }).click();
  const create = page.locator('[data-testid^="mapping-REQ-"]', { hasText: "Create shipments" });
  await expect(create.getByText("Supported", { exact: true })).toBeVisible();
  await expect(create.getByText(/POST \/shipments/).first()).toBeVisible();
  // findings come from the uploaded contract, not from the payments demo
  await expect(page.locator('[data-testid^="mapping-REQ-"]').filter({ hasText: /Northstar|transfer/i })).toHaveCount(0);
});

test("knowledge base search and the evaluations tab load real data", async ({ page }) => {
  await page.goto("/knowledge");
  await page.getByLabel("Search query").fill("idempotency for payment retries");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText("KB-STD-004").first()).toBeVisible();
  await page.goto("/evaluations");
  await expect(page.locator('a[aria-current="page"]', { hasText: "Evaluations" })).toBeVisible();
});
