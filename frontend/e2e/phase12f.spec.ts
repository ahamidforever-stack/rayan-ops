import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn } from "./helpers";

async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}

test("parent app layout: children list, child page, inbox, payments summary, settings", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 });
  await signIn(page, "demoparent01@demo.example");
  const nav = page.getByRole("navigation", { name: "Main" });
  const kids = page.getByRole("region", { name: "My children" });
  await expect(kids).toBeVisible();
  await clean(page, "home list");
  await kids.getByRole("button").first().click();
  await expect(page.getByRole("button", { name: "All children" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Daily updates for/ })).toBeVisible();
  await clean(page, "child page");
  await page.getByRole("button", { name: "All children" }).click();

  await nav.getByRole("button", { name: /^Messages/ }).click();
  await expect(page.getByRole("list", { name: "Conversations" })).toBeVisible();
  await clean(page, "inbox");

  await nav.getByRole("button", { name: "Payments" }).click();
  await expect(page.getByRole("list", { name: "Balance summary" }).or(page.getByLabel("Balance summary"))).toBeVisible();
  await expect(page.getByText("Total due")).toBeVisible();
  await clean(page, "payments");

  await nav.getByRole("button", { name: "Paperwork" }).click();
  await expect(page.getByRole("heading", { name: "Paperwork" })).toBeVisible();
  await clean(page, "paperwork");

  await nav.getByRole("button", { name: "More" }).click();
  const box = page.getByLabel("Email me the daily report");
  await expect(box).toBeChecked();
  await box.click();
  await expect(page.getByText(/Daily report emails are off/)).toBeVisible();
  await expect(box).not.toBeChecked();
  await box.click();
  await expect(page.getByText(/Daily report emails are on/)).toBeVisible();
  await clean(page, "more");
});

test("parent can ask to close the account and take the request back", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 });
  await signIn(page, "demoparent01@demo.example");
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "More" }).click();
  await expect(page.getByRole("heading", { name: "Close my account" })).toBeVisible();
  await page.getByRole("button", { name: "Ask the center to close my account" }).click();
  await expect(page.getByText(/Your request was sent/)).toBeVisible();
  await clean(page, "close account");
  await page.getByRole("button", { name: "Cancel my request" }).click();
  await expect(page.getByRole("button", { name: "Ask the center to close my account" })).toBeVisible();
});
