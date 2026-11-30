import { expect, Page } from "@playwright/test";
import { createHmac } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const PASSWORD = "E2e-Password-2026";
const SECRET_FILE = join(tmpdir(), "rayan-e2e-director-secret.txt");

export async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByPlaceholder("Email").fill(email);
  await page.getByPlaceholder("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export function totp(secret: string): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const ch of secret.replace(/=+$/, "").toUpperCase()) bits += alphabet.indexOf(ch).toString(2).padStart(5, "0");
  const key = Buffer.from((bits.match(/.{8}/g) ?? []).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 0xf;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

/** Managers use two-step sign-in: enroll on the first sign-in of a run, then reuse the saved key. */
export async function signInDirector(page: Page) {
  await signIn(page, "director@demo.example");
  const enrolling = page.getByRole("heading", { name: "Set up two-step sign-in" });
  const codeBox = page.getByPlaceholder("6-digit code");
  await expect(enrolling.or(codeBox).first()).toBeVisible();
  if (await enrolling.isVisible()) {
    const secret = (await page.locator("code").innerText()).trim();
    writeFileSync(SECRET_FILE, secret);
    await codeBox.fill(totp(secret));
    await page.getByRole("button", { name: "Confirm" }).click();
  } else {
    if (!existsSync(SECRET_FILE)) throw new Error("director is enrolled but no saved key; run the whole suite");
    await codeBox.fill(totp(readFileSync(SECRET_FILE, "utf8").trim()));
    await page.getByRole("button", { name: "Sign in" }).click();
  }
  await expect(page.getByRole("heading", { name: /Dashboard/ })).toBeVisible();
}
