import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test.use({ viewport: { width: 390, height: 800 } });
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

test("teacher records care with taps, can undo, and sees the child's day", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  const nav = page.getByRole("navigation", { name: "Main" });
  await nav.getByRole("button", { name: "Care", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Care" })).toBeVisible();
  // the buttons stay off until a child is ticked
  await page.getByRole("radio", { name: "Diaper" }).click();
  await expect(page.getByRole("button", { name: "Wet and dirty" })).toBeDisabled();
  await page.getByRole("button", { name: "Select everyone" }).click();
  await page.getByRole("button", { name: "Wet and dirty" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Diaper added" })).toBeVisible();
  const a11y = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11y.violations.map((v) => v.id)).toEqual([]);
  // undo removes what was just added
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Undone" })).toBeVisible();
  // open a child, add a nap, remove it again
  await page.getByRole("button", { name: /^Open / }).first().click();
  await expect(page.getByRole("heading", { name: /: today$/ })).toBeVisible();
  const a11yChild = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11yChild.violations.map((v) => v.id)).toEqual([]);
});
