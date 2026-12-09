import { expect, test } from "@playwright/test";

import { PASSWORD, signIn, signInDirector } from "./helpers";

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
test("director sees the dashboard, forecast and reports", async ({ page }) => {
  await signInDirector(page);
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

test("director can confirm a setting as is", async ({ page }) => {
  await signInDirector(page);
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await page.getByLabel(/Show only items that need confirmation/).check();
  const first = page.getByRole("button", { name: "Confirm as is" }).first();
  await expect(first).toBeVisible();
  const before = await page.getByRole("button", { name: "Confirm as is" }).count();
  await first.click();
  await expect(page.getByRole("status")).toContainText("Saved");
  await expect(page.getByRole("button", { name: "Confirm as is" })).toHaveCount(before - 1);
});

// ---- Phase 6: classroom routines and daily tasks
test("teacher has a My day list that explains when there are no tasks", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await page.getByRole("button", { name: "My day", exact: true }).click();
  await expect(page.getByRole("heading", { name: /My day/ })).toBeVisible();
  await expect(page.getByText(/no classroom tasks today/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Room tasks" })).toHaveCount(0);
});

test("director sees sample routines for every room and can confirm one", async ({ page }) => {
  await signInDirector(page);
  await page.getByRole("button", { name: "Room tasks", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Room tasks" })).toBeVisible();
  await page.getByRole("button", { name: "Edit routines" }).click();
  for (const room of ["Infant", "Toddler", "Preschool"]) await expect(page.getByRole("heading", { name: new RegExp(`^${room}`) , level: 3 })).toBeVisible();
  await expect(page.getByLabel("Name of task Diaper changes (morning)")).toHaveCount(2); // infant and toddler
  const confirm = page.getByRole("button", { name: /Confirm the whole Toddler routine/ });
  await confirm.click();
  await expect(page.getByText("Toddler routine confirmed.")).toBeVisible();
  // only the Infant task is still waiting for confirmation (Toddler was just confirmed)
  await expect(page.getByRole("button", { name: "Confirm: Diaper changes (morning)" })).toHaveCount(1);
});

test("director sees the money cards and can add and remove an expense", async ({ page }) => {
  await signInDirector(page);
  await expect(page.getByLabel("Total revenue")).toBeVisible();
  await expect(page.getByLabel("Total expenses")).toBeVisible();
  await expect(page.getByLabel("Net income")).toBeVisible();
  await page.getByLabel("Period").selectOption("six_months");
  await expect(page.getByLabel("Total revenue")).toContainText("total revenue");
  await page.getByRole("button", { name: "Finance", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Expenses and overheads" })).toBeVisible();
  await page.getByLabel("What").fill("E2E test rent");
  await page.getByLabel(/^Amount/).fill("1234.50");
  await page.getByLabel("Repeats").selectOption("none");
  await page.getByRole("button", { name: "Add expense" }).click();
  await expect(page.getByText("Expense added")).toBeVisible();
  await expect(page.getByRole("cell", { name: "E2E test rent", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Remove E2E test rent" }).click();
  await expect(page.getByText("Removed E2E test rent")).toBeVisible();
});

test("teacher has no finance screen", async ({ page }) => {
  await signIn(page, "teacher@demo.example");
  await expect(page.getByRole("heading", { name: "Rooms" })).toBeVisible(); // wait until signed in
  await expect(page.getByRole("button", { name: "Finance" })).toHaveCount(0);
  const r = await page.request.get("/api/finance/summary");
  expect(r.status()).toBe(403);
});
