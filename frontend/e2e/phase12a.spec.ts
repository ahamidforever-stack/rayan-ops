import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn } from "./helpers";

async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}

test.use({ viewport: { width: 390, height: 780 } });

test("the app can be installed: manifest, icons and a private-data-safe service worker are served", async ({ request }) => {
  const m = await request.get("/manifest.webmanifest");
  expect(m.ok()).toBeTruthy();
  const j = await m.json();
  expect(j.display).toBe("standalone");
  expect(j.start_url).toBe("/");
  for (const icon of j.icons) expect((await request.get(icon.src)).ok(), icon.src).toBeTruthy();
  expect((await request.get("/apple-touch-icon.png")).ok()).toBeTruthy();
  const sw = await (await request.get("/sw.js")).text();
  expect(sw).toContain("/api");          // the private paths are excluded from caching
  expect(sw).not.toMatch(/fetch\(["']\/api/);
});

test("parent app on a phone: bottom menu, no sideways scrolling, install help, sign out", async ({ page }) => {
  await signIn(page, "demoparent01@demo.example");
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("button", { name: "Home" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await clean(page, "phone today");
  await nav.getByRole("button", { name: "Payments" }).click();
  await expect(page.getByRole("table", { name: "Your invoices" })).toBeVisible();
  await clean(page, "phone pay");
  await nav.getByRole("button", { name: "More" }).click();
  await expect(page.getByRole("heading", { name: "Put Rayan on your phone" })).toBeVisible();
  await clean(page, "phone more");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByPlaceholder("Email")).toBeVisible();
});
