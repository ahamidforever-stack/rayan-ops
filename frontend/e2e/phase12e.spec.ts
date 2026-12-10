import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn, signInDirector } from "./helpers";

async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

test("parent asks for a one-time pickup and sends a record; the director answers", async ({ page, browser }) => {
  const who = `Visitor ${Date.now()}`;
  const day = new Date(); day.setDate(day.getDate() + 2);
  await page.setViewportSize({ width: 390, height: 780 });
  await signIn(page, "demoparent01@demo.example");
  await page.getByRole("region", { name: "My children" }).getByRole("button").first().click();
  await page.getByRole("button", { name: /^Someone else picks up/ }).first().click();
  await page.getByLabel("Full name").fill(who);
  await page.getByLabel("Phone").fill("555-0199");
  await page.getByLabel("Day").fill(iso(day));
  await page.getByRole("button", { name: "Ask the center" }).click();
  await expect(page.getByText(/Request sent/)).toBeVisible();
  await clean(page, "parent pickup request");

  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "Paperwork" }).click();
  await page.getByRole("button", { name: /^Send a record for/ }).first().click();
  await page.getByLabel(/File \(PDF or photo\)/).setInputFiles({ name: "shots.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 demo") });
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText(/File received/)).toBeVisible();

  const dctx = await browser.newContext();
  const dp = await dctx.newPage();
  await signInDirector(dp);
  await dp.getByRole("button", { name: "Family desk" }).click();
  await expect(dp.getByRole("cell", { name: new RegExp(`^${who} \\(other\\)`) })).toBeVisible();
  await clean(dp, "family desk");
  await dp.getByRole("button", { name: `Approve ${who}` }).click();
  await expect(dp.getByText(/Approved for/)).toBeVisible();
  await dctx.close();

  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "More" }).click();
  await expect(page.getByRole("heading", { name: "Calendar" })).toBeVisible();
  await expect(page.getByText(new RegExp(`${who} will pick up`))).toBeVisible();
  await clean(page, "parent calendar");
});

test("settings are grouped, searchable and use plain inputs", async ({ page }) => {
  await signInDirector(page);
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await expect(page.getByText("Messages and quiet hours")).toBeVisible();
  await page.getByLabel("Find a setting").fill("quiet");
  await expect(page.getByRole("table", { name: "Messages and quiet hours" })).toBeVisible();
  await expect(page.getByLabel("Value of urgent_bypasses_quiet_hours")).toBeVisible();
  await clean(page, "settings");
});
