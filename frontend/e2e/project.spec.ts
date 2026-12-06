import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const screenshots = process.env.P05_SCREENSHOT_DIR || fileURLToPath(new URL("../../docs/screenshots", import.meta.url));

test("runs the ReAct loop, shows gate rejections and documents the running application", async ({ page }) => {
  const key = process.env.P05_API_KEY;
  if (!key) throw new Error("P05_API_KEY is required for end-to-end testing");
  const failures: string[] = [];
  page.on("pageerror", (error) => failures.push(error.message));

  await page.goto("/");
  await page.getByLabel("API key", { exact: true }).fill(key);
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();

  // Default fixture run: four typed calls, each validated, ending in a final answer.
  const created = page.waitForResponse((response) =>
    response.request().method() === "POST" && new URL(response.url()).pathname === "/api/v1/runs");
  await page.getByRole("button", { name: "Run the loop", exact: true }).click();
  expect((await created).status()).toBe(201);
  await expect(page.locator(".run-panel .status-completed")).toBeVisible({ timeout: 15000 });
  await expect(page.locator(".run-panel")).toContainText("eligible for a refund");
  await expect(page.locator(".step-card")).toHaveCount(4);
  await expect(page.locator(".replay-bar")).toBeVisible();
  await page.screenshot({ path: join(screenshots, "react-lab.png"), fullPage: true });

  // Gate rejection: a proposal tries to set tenant_id. Nothing runs for that step.
  await page.getByLabel("Injected scenario").selectOption("tenant_injection");
  await page.getByRole("button", { name: "Run the loop", exact: true }).click();
  await expect(page.locator(".verdict-rejected").first()).toBeVisible({ timeout: 15000 });
  await expect(page.locator(".run-panel")).toContainText("TENANT_ARGUMENT_REJECTED");
  await expect(page.locator(".run-panel .status-completed")).toBeVisible();
  await page.getByLabel("Injected scenario").selectOption("none");

  // Retry: the first order lookup times out once; a read-only retry recovers.
  await page.getByLabel("Injected scenario").selectOption("transient_timeout");
  await page.getByRole("button", { name: "Run the loop", exact: true }).click();
  await expect(page.locator(".outcome-line").first()).toContainText("2 attempts", { timeout: 15000 });
  await page.getByLabel("Injected scenario").selectOption("none");

  await page.getByRole("button", { name: "Tool Registry", exact: true }).click();
  await expect(page.locator(".tool-registry-card")).toHaveCount(4);
  await expect(page.getByRole("heading", { name: "order_status" })).toBeVisible();
  await page.screenshot({ path: join(screenshots, "tool-registry.png"), fullPage: true });

  await page.getByRole("button", { name: "Run History", exact: true }).click();
  await expect(page.locator(".history-table tbody tr")).not.toHaveCount(0);
  await expect(page.locator(".audit-card")).toContainText("tool.executed");
  await page.screenshot({ path: join(screenshots, "run-history.png"), fullPage: true });

  await page.getByRole("button", { name: "About this Project", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Deny by default" })).toBeVisible();
  await page.screenshot({ path: join(screenshots, "knowledge-base.png"), fullPage: true });

  await page.getByRole("button", { name: "Code Explained", exact: true }).click();
  await page.getByRole("button", { name: "policy.py", exact: true }).click();
  await expect(page.locator(".source-code")).toContainText("def authorize");
  await page.screenshot({ path: join(screenshots, "code-explained.png"), fullPage: true });

  await page.getByRole("button", { name: "API Explorer", exact: true }).click();
  await expect(page.locator(".api-row").first()).toBeVisible();
  await page.screenshot({ path: join(screenshots, "api-explorer.png"), fullPage: true });

  await page.getByRole("button", { name: "Check My Understanding", exact: true }).click();
  const grade = page.getByRole("button", { name: "Check all 7 answers" });
  await expect(grade).toBeDisabled();
  const questions = page.locator("article.question");
  await expect(questions).toHaveCount(7);
  for (let index = 0; index < 7; index += 1) {
    await questions.nth(index).getByRole("button").first().click();
  }
  await grade.click();
  await expect(page.getByRole("status")).toContainText("/ 7 correct");
  await page.screenshot({ path: join(screenshots, "understanding.png"), fullPage: true });

  expect(failures).toEqual([]);
});

test("the layout works at phone width without horizontal scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await page.screenshot({ path: join(screenshots, "mobile.png"), fullPage: false });
});
