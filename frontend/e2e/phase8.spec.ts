import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn, signInDirector } from "./helpers";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

async function clean(page: import("@playwright/test").Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id}`), where).toEqual([]);
}

test("teacher sees the check-in board, not the family or health screens", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("button", { name: "Check-in", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Check-in/ }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Families", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Health", exact: true })).toHaveCount(0);
  await clean(page, "teacher check-in board");
});

test("director screens: check-in, families, health", async ({ page }) => {
  await signInDirector(page);
  for (const tab of ["Check-in", "Families", "Health"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await expect(page.getByRole("main")).toBeVisible();
    await clean(page, `director ${tab}`);
  }
});

test("a parent sees only the family portal and can open health info", async ({ page }) => {
  await signIn(page, "demoparent01@demo.example");
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Operations", exact: true })).toHaveCount(0);
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "Paperwork" }).click();
  await page.getByRole("button", { name: /Health information for/ }).first().click();
  await expect(page.getByRole("button", { name: "Save health information" })).toBeVisible();
  await clean(page, "parent portal");
});

test("invite link shows the set-password screen", async ({ page }) => {
  await page.goto("/?invite=not-a-real-token");
  await expect(page.getByRole("heading", { name: "Welcome to Rayan Academy" })).toBeVisible();
  await page.getByLabel("New password").fill("a-long-enough-password-1");
  await page.getByRole("button", { name: /Save password/ }).click();
  await expect(page.getByRole("alert")).not.toHaveText("");
  await clean(page, "set password");
});
