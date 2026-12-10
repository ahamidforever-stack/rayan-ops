import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test.use({ viewport: { width: 390, height: 800 } });
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

test("my day and schedule fit the phone and pass the accessibility scan", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "My day" }).click();
  await expect(page.getByRole("heading", { name: /^My day/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "My schedule" })).toBeVisible();
  // nothing makes the whole page scroll sideways
  const wide = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(wide).toBe(false);
  const a11y = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11y.violations.map((v) => v.id)).toEqual([]);
});

test("staff notifications screen says they are off until the director turns them on", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "More" }).click();
  await page.getByRole("button", { name: "Notifications" }).click();
  await expect(page.getByRole("heading", { name: "Notifications" })).toBeVisible();
  await expect(page.getByText(/not turned on/)).toBeVisible();
  const a11y = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11y.violations.map((v) => v.id)).toEqual([]);
});

test("a notification link opens the right tab in the phone app", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.goto("/?tab=messages");
  await expect(page.getByRole("heading", { name: "Messages" })).toBeVisible();
});
