import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

/**
 * Account journeys in a real browser. The API is answered by page.route so
 * the test runs without a backend (as in CI); the backend's own behaviour is
 * covered by its pytest suite.
 */

const USER = {
  id: "8b6f2d4e-0000-4000-8000-000000000001",
  email: "kamal@example.az",
  full_name: "Kamal Aliyev",
  phone: null,
  role: "CUSTOMER",
  preferred_language: "en",
  created_at: "2026-12-10T08:00:00Z",
};

async function fakeBackend(page: Page) {
  let loggedIn = false;
  const csrfHeaders: (string | null)[] = [];

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/v1", "");
    const key = `${request.method()} ${path}`;

    if (key === "GET /health") return route.fulfill({ json: { status: "ok" } });
    if (key === "GET /auth/me") {
      return loggedIn
        ? route.fulfill({ json: USER })
        : route.fulfill({
            status: 401,
            json: { error: { code: "not_authenticated", message: "", details: [], request_id: "r" } },
          });
    }
    if (key === "POST /auth/register") return route.fulfill({ status: 204 });
    if (key === "POST /auth/login") {
      loggedIn = true;
      return route.fulfill({
        json: USER,
        headers: { "Set-Cookie": "mufta_csrf=csrf-e2e; Path=/; SameSite=Lax" },
      });
    }
    if (key === "POST /auth/logout") {
      csrfHeaders.push(request.headers()["x-csrf-token"] ?? null);
      loggedIn = false;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ status: 404 });
  });

  return { csrfHeaders };
}

test("a visitor signs up, confirms by email, logs in, and logs out", async ({ page }) => {
  const backend = await fakeBackend(page);
  await page.goto("/");

  await page.getByRole("link", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/register$/);
  await page.getByLabel("Full name").fill("Kamal Aliyev");
  await page.getByLabel("Email").fill("kamal@example.az");
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();

  // No account access until the emailed link is opened.
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await page.getByRole("link", { name: "Back to log in" }).click();
  await page.getByLabel("Email").fill("kamal@example.az");
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByRole("button", { name: "Log in" }).click();

  // Logging in opens the home page; the account page is in the menu.
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Hello, Kamal Aliyev" })).toBeVisible();

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("link", { name: "Log in" })).toBeVisible();
  expect(backend.csrfHeaders).toEqual(["csrf-e2e"]);
});

test("the account page sends logged-out visitors to log in", async ({ page }) => {
  await fakeBackend(page);
  await page.goto("/account");

  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
});
