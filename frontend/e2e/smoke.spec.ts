import { expect, test } from "@playwright/test";

test("home page loads and the footer links its sections", async ({ page }) => {
  await page.goto("/");

  await expect(
    page.getByRole("heading", { level: 1, name: /compare itemized repair quotes/i }),
  ).toBeVisible();
  await expect(page.getByRole("status")).toBeVisible();

  await page
    .getByRole("navigation", { name: "About Mufta.az" })
    .getByRole("link", { name: "Compare quotes" })
    .click();
  await expect(page).toHaveURL(/\/#compare$/);
  await expect(page.getByRole("table", { name: /example offers/i })).toBeInViewport();
});

test("main navigation reaches each section", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });

  await nav.getByRole("link", { name: "Community" }).click();
  await expect(page).toHaveURL(/\/community$/);
  await expect(page.getByRole("heading", { level: 1, name: "Community" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Community" })).toHaveAttribute("aria-current", "page");

  await nav.getByRole("link", { name: "Home" }).click();
  await expect(page).toHaveURL(/\/$/);
});

test("the home page search opens Garages with the query", async ({ page }) => {
  await page.goto("/");

  await page.getByLabel("Garage name").fill("Nəsimi");
  await page.getByRole("button", { name: "Find a garage" }).click();

  await expect(page).toHaveURL(/\/garages\?q=N%C9%99simi$/);
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the menu button opens the navigation", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("navigation", { name: "Main" })).toBeHidden();

    await page.getByRole("button", { name: "Open menu" }).click();
    const menu = page.getByRole("dialog");
    await menu.getByRole("link", { name: "Community" }).click();

    await expect(page).toHaveURL(/\/community$/);
    await expect(menu).toBeHidden();
    await expect(page.getByRole("heading", { level: 1, name: "Community" })).toBeVisible();
  });
});
