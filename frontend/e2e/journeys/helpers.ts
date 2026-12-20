import { randomBytes } from "node:crypto";

import { expect } from "@playwright/test";
import type { Browser, Page } from "@playwright/test";

import { backend } from "./backend";

export const PASSWORD = "Journey-pass-2026";

/** The verified test garage made by global-setup.ts. */
export function testGarage() {
  const { E2E_GARAGE_NAME: name, E2E_GARAGE_EMAIL: email, E2E_GARAGE_PASSWORD: password } = process.env;
  if (!name || !email || !password) throw new Error("global-setup.ts did not create the test garage");
  return { name, email, password };
}

/** The admin account made by global-setup.ts. */
export function testAdmin() {
  const { E2E_ADMIN_EMAIL: email, E2E_ADMIN_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("global-setup.ts did not create the admin");
  return { email, password };
}

export function uniqueEmail(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}${randomBytes(3).toString("hex")}@e2e.mufta.az`;
}

/** A separate browser session (own cookies) whose map tiles never hit the internet. */
export async function newSession(browser: Browser): Promise<Page> {
  const context = await browser.newContext();
  await context.route("https://*.tile.openstreetmap.org/**", (route) => route.fulfill({ status: 204 }));
  await context.route("https://tile.openstreetmap.org/**", (route) => route.fulfill({ status: 204 }));
  return context.newPage();
}

export async function signUp(page: Page, fullName: string, email: string): Promise<void> {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(fullName);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  // No login before the email is confirmed; the journeys confirm it as an operator would.
  backend(["python", "-m", "app.modules.accounts.cli", "confirm-email", "--email", email]);
  await logIn(page, email, PASSWORD);
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: `Hello, ${fullName}` })).toBeVisible();
}

export async function logIn(page: Page, email: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).not.toHaveURL(/\/login$/);
  // Accounts made by an admin or the CLI start in Azerbaijani; the journeys
  // read the English text, so switch the way a user would (saved to the account).
  // Wait for the save too: a page opened before it lands loads the old language.
  // Already English: the button does nothing and nothing is saved.
  if ((await page.locator("html").getAttribute("lang")) !== "en") {
    const saved = page.waitForResponse(
      (r) => r.url().endsWith("/api/v1/users/me") && r.request().method() === "PATCH" && r.ok(),
    );
    await page.getByRole("button", { name: "English" }).first().click();
    await saved;
  }
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
}
