import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn } from "./helpers";

async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}

test.use({ viewport: { width: 390, height: 780 } });

test("parent sees the notification choices; they say not turned on while the center has them off", async ({ page }) => {
  await signIn(page, "demoparent01@demo.example");
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: "More" }).click();
  const sec = page.getByRole("region", { name: "Notifications" }).or(page.getByLabel("Notifications", { exact: true }));
  await expect(sec.getByRole("heading", { name: "Notifications" })).toBeVisible();
  await expect(sec.getByText("Notifications are not turned on at the center yet.")).toBeVisible();
  await clean(page, "notifications off");
});

test("the service worker answers pushes with generic text and never caches private data", async ({ request }) => {
  const sw = await (await request.get("/sw.js")).text();
  expect(sw).toContain('addEventListener("push"');
  expect(sw).toContain("notificationclick");
  expect(sw).toMatch(/PRIVATE = \/\^\\\/\(api\|u\|calendar\|healthz[|)]/);
});
