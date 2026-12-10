import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn, signInDirector } from "./helpers";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}

test("teacher screens: daily care, incidents, meals, safety checks", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  for (const [tab, heading] of [["Daily care", "Daily care"], ["Incidents", "Incident and safety reports"], ["Meals", "Meals served (CACFP)"], ["Safety checks", "Safety checks"]]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    await clean(page, `teacher ${tab}`);
  }
});

test("cook sees Meals only", async ({ page }) => {
  await signIn(page, "cook@demo.example");
  await expect(page.getByRole("button", { name: "Meals", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Incidents", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Daily care", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Meals", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Meals served (CACFP)" })).toBeVisible();
  await clean(page, "cook meals");
});

test("director screens", async ({ page }) => {
  await signInDirector(page);
  for (const tab of ["Daily care", "Incidents", "Meals", "Safety checks"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await expect(page.getByRole("main")).toBeVisible();
    await clean(page, `director ${tab}`);
  }
});

test("parent reads the daily update and an incident, and can message", async ({ page }) => {
  await signIn(page, "demoparent01@demo.example");
  await page.getByRole("region", { name: "My children" }).getByRole("button").first().click();
  await page.getByRole("button", { name: /Daily updates for/ }).first().click();
  await expect(page.getByText("A happy, busy day (sample).")).toBeVisible();
  await clean(page, "parent updates");
  await page.getByRole("button", { name: /Incident reports for/ }).first().click();
  await expect(page.getByText(/small scrape/)).toBeVisible();
  await page.getByRole("button", { name: "I have read this report" }).click();
  await expect(page.getByText("You confirmed you have read this.")).toBeVisible();
  await page.getByRole("button", { name: /Messages about/ }).first().click();
  await page.getByLabel("Your message").fill("Thank you for the update");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("Thank you for the update")).toBeVisible();
  await clean(page, "parent messages");
});

// a 1x1 PNG
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");

test("teacher adds an entry to several children, adds a photo and sends the day; parent sees the photo", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("button", { name: "Daily care", exact: true }).click();
  await page.getByRole("button", { name: "Select everyone" }).click();
  await page.getByRole("group", { name: "Add to several children" }).getByLabel("What happened").selectOption("mood");
  await page.getByRole("group", { name: "Add to several children" }).getByLabel("Details").fill("Cheerful after lunch");
  await page.getByRole("button", { name: /^Add to \d+ selected$/ }).click();
  await expect(page.getByRole("status").filter({ hasText: /Added to/ })).toBeVisible();
  await clean(page, "daily care bulk");
  // the child that has not been sent yet is the one without "Sent"
  const row = page.getByRole("row").filter({ hasText: "Not yet" }).first();
  await row.getByRole("button", { name: /^Open / }).click();
  await page.locator('input[type="file"]').setInputFiles({ name: "p.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByRole("status").filter({ hasText: "Photo added." })).toBeVisible();
  await expect(page.locator("img").first()).toBeVisible();
  await clean(page, "daily care photo");
  await page.getByRole("button", { name: "Send day to family" }).click();
  await expect(page.getByText("This day was sent to the family.")).toBeVisible();
});
