import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn, signInDirector } from "./helpers";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}

test("parent pays an invoice on the practice page, then sets up and turns off auto-pay", async ({ page }) => {
  await signIn(page, "demoparent01@demo.example");
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "Payments" }).click();
  await expect(page.getByRole("heading", { name: "Invoices and payments" }).first()).toBeVisible();
  const table = page.getByRole("table", { name: "Your invoices" });
  await expect(table).toBeVisible();
  await expect(page.getByText(/state's Child Care Assistance/)).toHaveCount(0); // only shown inside details
  await clean(page, "parent invoices");
  await page.getByRole("button", { name: /^Details for invoice/ }).first().click();
  await expect(page.getByText(/covers its part separately/)).toBeVisible();
  await page.getByRole("button", { name: /^Pay \$/ }).first().click();
  await expect(page.getByRole("heading", { name: "Practice payment page" })).toBeVisible();
  await clean(page, "practice page");
  await page.getByRole("button", { name: "Pretend to pay" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Your payment was received" })).toBeVisible();
  await expect(page.getByText("Paid", { exact: true }).first()).toBeVisible();

  await page.getByRole("button", { name: "Set up auto-pay" }).click();
  await page.getByRole("button", { name: "Continue to the secure payment page" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "tick the box" })).toBeVisible();
  await page.getByLabel("I agree to auto-pay as described above").check();
  await page.getByRole("button", { name: "Continue to the secure payment page" }).click();
  await page.getByRole("button", { name: "Pretend to pay" }).click();
  await expect(page.getByText(/Auto-pay is on, using visa ending in 4242/)).toBeVisible();
  await clean(page, "autopay on");
  await page.getByRole("button", { name: "Turn off auto-pay" }).click();
  await expect(page.getByText("Auto-pay is off.", { exact: true })).toBeVisible();
});

test("director sees billing and records a check; a teacher has no billing screen", async ({ page, browser }) => {
  await signInDirector(page);
  await page.getByRole("button", { name: "Billing", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Billing", exact: true })).toBeVisible();
  await expect(page.getByRole("table", { name: "Invoices" })).toBeVisible();
  await clean(page, "director billing");
  await page.getByRole("button", { name: /^Open invoice INV-/ }).first().click();
  await page.getByLabel("Payment received ($)").fill("10.00");
  await page.getByLabel("Check or reference no.").fill("1001");
  await page.getByRole("button", { name: "Record payment" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Payment recorded" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Payments on this invoice" })).toBeVisible();
  await clean(page, "director invoice");

  const ctx = await browser.newContext({ baseURL: "http://localhost:5173" });
  const teacher = await ctx.newPage();
  await signIn(teacher, "teacher@demo.example");
  await expect(teacher.getByRole("heading", { name: "Rooms" }).first()).toBeVisible();
  await expect(teacher.getByRole("button", { name: "Billing", exact: true })).toHaveCount(0);
  await ctx.close();
});
