import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { PASSWORD, signIn, signInDirector } from "./helpers";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}

test("parent signs the agreement, the director signs for the center", async ({ page, browser }) => {
  await signIn(page, "demoparent01@demo.example");
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "Paperwork" }).click();
  await page.getByRole("button", { name: /^Agreements for/ }).first().click();
  await page.getByRole("button", { name: /^Open Enrollment agreement/ }).click();
  await expect(page.getByText(/ENROLLMENT AGREEMENT/)).toBeVisible();
  await clean(page, "parent agreement");
  await page.getByRole("button", { name: "Sign agreement" }).click();
  await expect(page.getByRole("alert").filter({ hasText: /agree/ })).toBeVisible(); // nothing ticked yet
  await page.getByLabel("I agree to use electronic records and signatures").check();
  await page.getByLabel("I have read this agreement and I agree to it").check();
  await page.getByLabel("Type your full name").fill("Demo Parent 01");
  await page.getByLabel("Your password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign agreement" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Your signature is saved" })).toBeVisible();
  await expect(page.getByText("Signed by you, waiting for the center").first()).toBeVisible();
  await clean(page, "parent signed");

  const ctx = await browser.newContext({ baseURL: "http://localhost:5173" });
  const dir = await ctx.newPage();
  await signInDirector(dir);
  await dir.getByRole("button", { name: "Agreements", exact: true }).click();
  await expect(dir.getByRole("heading", { name: "Enrollment agreements" })).toBeVisible();
  await clean(dir, "director agreements");
  await dir.getByRole("button", { name: /^Open agreement for/ }).first().click();
  await dir.getByRole("button", { name: "Sign for the center" }).click();
  await dir.getByLabel("Type your full name").fill("Demo Director");
  await dir.getByLabel("Your password").fill(PASSWORD);
  await dir.getByRole("button", { name: "Sign", exact: true }).click();
  await expect(dir.getByRole("status").filter({ hasText: "The agreement is complete" })).toBeVisible();
  await ctx.close();
});
