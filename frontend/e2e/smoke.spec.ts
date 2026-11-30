import { expect, test } from "@playwright/test";

const PASSWORD = "E2e-Password-2026";

async function signIn(page: import("@playwright/test").Page, email: string) {
  await page.goto("/");
  await page.getByPlaceholder("Email").fill(email);
  await page.getByPlaceholder("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("wrong password shows an error", async ({ page }) => {
  await page.goto("/");
  await page.getByPlaceholder("Email").fill("teacher@demo.example");
  await page.getByPlaceholder("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator(".error")).toContainText("wrong email or password");
});

test("teacher sees rooms and own training, but no staff or pay screens", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await expect(page.getByRole("heading", { name: "Rooms" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Staff", exact: true })).toHaveCount(0);
  await expect(page.getByText("Pay (restricted)")).toHaveCount(0);
  await page.getByRole("button", { name: "My training and requests" }).click();
  await expect(page.getByRole("heading", { name: "My training status" })).toBeVisible();
  await expect(page.locator(".badge.missing").first()).toBeVisible(); // missing items show red
});

test("teacher can send a time-off request", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("button", { name: "My training and requests" }).click();
  await page.getByLabel("From").fill("2026-12-23");
  await page.getByLabel("To").fill("2026-12-26");
  await page.getByRole("button", { name: "Send request" }).click();
  await expect(page.getByText("Request sent")).toBeVisible();
  await expect(page.getByText("time off 2026-12-23 to 2026-12-26")).toBeVisible();
});

test("teacher sees their schedule screen and no manager scheduling tools", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("button", { name: "My schedule" }).click();
  await expect(page.getByRole("heading", { name: "My schedule" })).toBeVisible();
  await expect(page.getByText("has not been published yet")).toBeVisible();
  await expect(page.getByRole("button", { name: "Build schedule" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Labor cost" })).toHaveCount(0);
});

test("kiosk: tap name, enter PIN, clock in; wrong PIN is refused", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kiosk_token", "demo-kiosk-token"));
  await page.goto("/kiosk");
  await expect(page.getByRole("button", { name: /Demo Lead Three/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /Demo Director/ })).toHaveCount(0); // salaried
  await page.getByRole("button", { name: /Demo Lead Three/ }).click();
  for (const d of "000000") await page.getByRole("button", { name: d, exact: true }).click();
  await page.getByRole("button", { name: "Clock in" }).click();
  await expect(page.locator(".error")).toContainText("wrong PIN");
  for (const d of "123456") await page.getByRole("button", { name: d, exact: true }).click();
  await page.getByRole("button", { name: "Clock in" }).click();
  await expect(page.getByRole("heading", { name: "Clocked IN" })).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByRole("button", { name: /Demo Lead Three/ })).toContainText("In");
});

test("a tablet without a code cannot clock anyone in", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kiosk_token", "wrong"));
  await page.goto("/kiosk");
  await expect(page.getByRole("heading", { name: "Set up this tablet" })).toBeVisible();
});

// ---- Phase 4: director dashboard, forecast and reports (managers use two-step sign-in)
import { createHmac } from "node:crypto";

function totp(secret: string): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const ch of secret.replace(/=+$/, "").toUpperCase()) bits += alphabet.indexOf(ch).toString(2).padStart(5, "0");
  const key = Buffer.from((bits.match(/.{8}/g) ?? []).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 0xf;
  const n = (h.readUInt32BE(o) & 0x7fffffff) % 1_000_000;
  return String(n).padStart(6, "0");
}

test("director sees the dashboard, forecast and reports", async ({ page }) => {
  await signIn(page, "director@demo.example");
  const secret = (await page.locator("code").innerText()).trim();
  await page.getByPlaceholder("6-digit code").fill(totp(secret));
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByRole("heading", { name: /Dashboard/ })).toBeVisible();
  await expect(page.getByText("children enrolled / capacity")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Occupancy by room" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Enquiry funnel" })).toBeVisible();
  await page.getByRole("button", { name: "Forecast", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Staffing forecast/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Minimum safe staffing (2 adults all day)" })).toBeVisible();
  await page.getByRole("button", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Leads and enrollment funnel" })).toBeVisible();
  await page.getByRole("button", { name: "Time clock hours" }).click();
  await expect(page.getByRole("heading", { name: "Time clock hours", level: 3 })).toBeVisible();
  await expect(page.getByRole("link", { name: /Download spreadsheet/ })).toBeVisible();
});
