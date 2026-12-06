import { expect, test } from "@playwright/test";

test("landing page loads and in-page navigation works", async ({ page }) => {
  await page.goto("/");

  await expect(
    page.getByRole("heading", { level: 1, name: /compare itemized repair quotes/i }),
  ).toBeVisible();
  await expect(page.getByRole("status")).toBeVisible();

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Compare quotes" }).click();
  await expect(page.getByRole("table", { name: /example offers/i })).toBeInViewport();
});
