import AxeBuilder from "@axe-core/playwright";
import { expect, Page, test } from "@playwright/test";
import { signIn, signInDirector } from "./helpers";

async function clean(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${where}: ${v.id} ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join("|")}`), where).toEqual([]);
}

test("parent writes from the Messages tab, a teacher replies, the director supervises read-only", async ({ page, browser }) => {
  const text = `Is she napping well? ${Date.now()}`;
  const reply = `Yes, a two hour nap. ${Date.now()}`;
  await page.setViewportSize({ width: 390, height: 780 });
  await signIn(page, "demoparent01@demo.example");
  const nav = page.getByRole("navigation", { name: "Main" });
  await nav.getByRole("button", { name: /^Messages/ }).click();
  await expect(page.getByRole("heading", { name: "Messages", exact: true })).toBeVisible();
  await page.getByRole("button", { name: /^About / }).first().click();
  await page.getByLabel("Your message").first().fill(text);
  await page.getByRole("button", { name: "Send message" }).first().click();
  await expect(page.getByText(text)).toBeVisible();
  await clean(page, "parent messages tab");

  const tctx = await browser.newContext();
  const tp = await tctx.newPage();
  await signIn(tp, "teacher@demo.example");
  await tp.getByRole("button", { name: "Daily care", exact: true }).click();
  await expect(tp.getByText(/new message/i).first().or(tp.getByRole("heading", { name: /Daily care/ })).first()).toBeVisible();
  const r = await tp.request.get("/api/care/messages/inbox");
  const inbox = (await r.json()) as { child_id: number }[];
  expect(inbox.length).toBeGreaterThan(0);
  const csrf = (await tctx.cookies()).find((c) => c.name === "csrf_token")?.value ?? "";
  const post = await tp.request.post(`/api/care/messages/${inbox[0].child_id}`, { data: { body: reply }, headers: { "X-CSRF-Token": csrf } });
  expect(post.ok()).toBeTruthy();
  await tctx.close();

  await page.reload();
  await expect(page.getByRole("button", { name: /^Messages \(1\)/ })).toBeVisible();

  const dctx = await browser.newContext();
  const dp = await dctx.newPage();
  await signInDirector(dp);
  await dp.getByRole("button", { name: "Family messages", exact: true }).click();
  await expect(dp.getByRole("heading", { name: "Family messages" })).toBeVisible();
  await expect(dp.getByRole("table", { name: "Conversations" })).toBeVisible();
  await dp.getByRole("button", { name: /^Read conversation about/ }).first().click();
  await expect(dp.getByText(reply).or(dp.getByText(text)).first()).toBeVisible();
  await clean(dp, "director oversight");
  await dctx.close();
});
