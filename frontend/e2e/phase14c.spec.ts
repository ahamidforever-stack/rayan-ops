import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test.use({ viewport: { width: 390, height: 800 } });
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

test("teacher messages tab lists who is waiting and lets her write to a family", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  const nav = page.getByRole("navigation", { name: "Main" });
  await nav.getByRole("button", { name: /^Messages/ }).click();
  await expect(page.getByRole("heading", { name: "Messages" })).toBeVisible();
  const a11y = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11y.violations.map((v) => v.id)).toEqual([]);
  await page.getByLabel("Write to a family").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Open messages" }).click();
  await expect(page.getByRole("button", { name: "Send message" })).toBeDisabled();
  await page.getByLabel("Your reply").fill("Thank you, we will see you tomorrow.");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("Thank you, we will see you tomorrow.")).toBeVisible();
  const a11yThread = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11yThread.violations.map((v) => v.id)).toEqual([]);
});

test("teacher files an incident from the phone and records telling the parent", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "More" }).click();
  await page.getByRole("button", { name: "Incidents" }).click();
  await page.getByRole("button", { name: "New report" }).click();
  await expect(page.getByRole("button", { name: "Save report" })).toBeDisabled();
  await page.getByRole("combobox").first().selectOption({ index: 1 });
  await page.getByRole("radio", { name: "Moderate" }).click();
  await page.getByLabel("What happened").fill("Bumped her knee on the shelf in the block area.");
  await page.getByLabel("What you did").fill("Cleaned it and put on a cold pack.");
  const a11yForm = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11yForm.violations.map((v) => v.id)).toEqual([]);
  await page.getByRole("button", { name: "Save report" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Report saved" })).toBeVisible();
  // keep it private so the family screens used by other tests are unchanged
  const card = page.getByRole("listitem").filter({ hasText: "Bumped her knee on the shelf" });
  await card.getByRole("radio", { name: "Phone" }).click();
  await card.getByRole("button", { name: "Told them, keep private" }).click();
  await expect(card.getByText(/Parent told \(phone\), not in the app/)).toBeVisible();
  const a11yList = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(a11yList.violations.map((v) => v.id)).toEqual([]);
});
