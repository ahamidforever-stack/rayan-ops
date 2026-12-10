import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test.use({ viewport: { width: 390, height: 800 } });

test("teacher phone app: tabs, roster, no manager screens, full-site switch", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  const nav = page.getByRole("navigation", { name: "Main" });
  for (const t of ["Today", "Care", "My day", "More"]) await expect(nav.getByRole("button", { name: t, exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: /^Today/ })).toBeVisible();
  const a11y = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(a11y.violations.map((v) => v.id)).toEqual([]);

  await nav.getByRole("button", { name: "More" }).click();
  await expect(page.getByRole("button", { name: "Incidents" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Finance" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Billing" })).toHaveCount(0);
  const a11yMore = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(a11yMore.violations.map((v) => v.id)).toEqual([]);

  await page.getByRole("button", { name: "Open the full site" }).click();
  await expect(page.getByRole("button", { name: "Check-in", exact: true })).toBeVisible();
});

test("office manager still gets the full site on a phone", async ({ page }) => {
  await signIn(page, "office@demo.example");
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
});

test("the phone app signs the teacher out after the idle time", async ({ page }) => {
  await page.clock.install();
  await signIn(page, "teacher@demo.example");
  await expect(page.getByRole("heading", { name: /^Today/ })).toBeVisible();
  await expect(page.getByText(/shift/i).first()).toBeVisible(); // today's settings have loaded
  await page.clock.runFor(11 * 60 * 1000);
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
});
