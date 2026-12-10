import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn } from "./helpers";

async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");

test("teacher posts an announcement; a photo needs the children shown; the parent reads it and can take it down", async ({ page, browser }) => {
  const title = `Picnic day ${Date.now()}`;
  await signIn(page, "teacher@demo.example");
  await page.getByRole("button", { name: "Announcements", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Announcements", exact: true })).toBeVisible();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Message").fill("Please bring a hat and water.");
  // a photo without saying who is in it is refused
  await page.getByLabel("Photos (optional)").setInputFiles({ name: "a.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByText("Which children are in these photos?")).toBeVisible();
  await page.getByRole("button", { name: "Send announcement" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "choose the children shown" })).toBeVisible();
  await clean(page, "teacher announcements");
  await page.getByLabel("Photos (optional)").setInputFiles([]);
  await page.getByRole("button", { name: "Send announcement" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Announcement sent to families." })).toBeVisible();

  const ctx = await browser.newContext({ viewport: { width: 390, height: 780 } });
  const p2 = await ctx.newPage();
  await signIn(p2, "demoparent01@demo.example");
  await expect(p2.getByRole("heading", { name: "News from the center" })).toBeVisible();
  await expect(p2.getByRole("heading", { name: title })).toBeVisible();
  await clean(p2, "parent news");
  await ctx.close();

  await page.getByRole("button", { name: `Take down “${title}”` }).click();
  await expect(page.getByRole("status").filter({ hasText: "Announcement taken down." })).toBeVisible();
});
