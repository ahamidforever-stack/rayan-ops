import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn, signInDirector } from "./helpers";

// WCAG 2.1 A and AA automated checks on every screen. Automated checks find about a third of
// accessibility problems; docs/ACCESSIBILITY.md lists the manual checks.
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

const found: string[] = [];

async function scan(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  found.push(...r.violations.map((v) => `${where}: ${v.id} (${v.impact}) ${v.help} -> ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`));
}

test.afterEach(() => {
  const mine = found.splice(0);
  expect(mine, mine.join("\n")).toEqual([]);
});

test("sign-in page has no accessibility violations", async ({ page }) => {
  await page.goto("/");
  await scan(page, "sign in");
});

test("teacher screens", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await expect(page.getByRole("heading", { name: "Rooms" })).toBeVisible();
  await scan(page, "teacher home");
  for (const tab of ["My day", "My schedule", "My training and requests"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await scan(page, `teacher ${tab}`);
  }
});

test("kiosk screens", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kiosk_token", "demo-kiosk-token"));
  await page.goto("/kiosk");
  await expect(page.getByRole("button", { name: /Demo Lead Three/ })).toBeVisible();
  await scan(page, "kiosk names");
  await page.getByRole("button", { name: /Demo Lead Three/ }).click();
  await scan(page, "kiosk PIN");
});

test("manager screens", async ({ page }) => {
  test.setTimeout(120_000);
  await signInDirector(page);
  const tabs = ["Dashboard", "Operations", "Room tasks", "Finance", "Settings", "Forecast", "Leads", "Tasks", "Waitlist", "Rate sheets", "Reports", "Children", "Schedule",
    "My schedule", "Scheduling setup", "Time clock", "Email review", "My calendar link", "Staff", "Training", "Requests", "My profile", "Rooms and templates"];
  for (const tab of tabs) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await page.waitForLoadState("networkidle");
    await scan(page, `manager ${tab}`);
    if (tab === "Finance") {
      await page.getByRole("button", { name: /^Set amounts:/ }).first().click().catch(() => undefined);
      await scan(page, "manager finance forms");
    }
    if (tab === "Room tasks") {
      await page.getByRole("button", { name: "Edit routines" }).click();
      await expect(page.getByRole("heading", { name: "Daily routines" })).toBeVisible();
      await scan(page, "manager routine editor");
    }
  }
});
