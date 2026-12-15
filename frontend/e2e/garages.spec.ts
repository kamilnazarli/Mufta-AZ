import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

const CATEGORIES = [
  { id: "c1", code: "ENGINE", name_en: "Engine", name_az: "Mühərrik" },
  { id: "c2", code: "BRAKES", name_en: "Brakes", name_az: "Əyləc sistemi" },
];

function garage(id: string, name: string, lat: number, lon: number, category: (typeof CATEGORIES)[number]) {
  return {
    id,
    slug: id,
    name,
    address_line: "Test küç. 1",
    city: "Bakı",
    district: null,
    latitude: lat,
    longitude: lon,
    phone: "+994000000101",
    is_demo: true,
    is_verified: false,
    cover_photo: null,
    rating: { average: 4.5, count: 2 },
    distance_km: null,
    services: [category],
    starting_price: { amount: "20.00", currency: "AZN" },
    is_open_now: true,
  };
}

const GARAGES = [
  garage("engine-house", "Engine House", 40.385, 49.827, CATEGORIES[0]!),
  garage("brake-point", "Brake Point", 40.393, 49.808, CATEGORIES[1]!),
];

/** A fake API, plus blank map tiles so the test never depends on the internet. */
async function fakeBackend(page: Page) {
  await page.route("https://tile.openstreetmap.org/**", (route) => route.fulfill({ status: 204 }));
  await page.route("**/api/v1/**", (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace("/api/v1", "");
    if (path === "/auth/me") return route.fulfill({ status: 401, json: { error: { code: "not_authenticated", message: "", details: [], request_id: null } } });
    if (path === "/health") return route.fulfill({ json: { status: "ok" } });
    if (path === "/service-categories") return route.fulfill({ json: CATEGORIES });
    if (path === "/garages/cities") return route.fulfill({ json: [{ city: "Bakı", garage_count: 2 }] });
    if (path === "/garages/brake-point") {
      return route.fulfill({
        json: {
          ...GARAGES[1],
          description: "Brake pads, discs and fluid.",
          email: null,
          website: null,
          is_accepting_requests: true,
          photos: [{ url: "/demo/garages/tyres.jpg", alt: "Stacked tyres" }],
          service_prices: [{ category: CATEGORIES[1], starting_price: { amount: "20.00", currency: "AZN" } }],
          working_hours: [{ weekday: 0, opens_at: "09:00:00", closes_at: "18:00:00" }],
          rating_breakdown: { "1": 0, "2": 0, "3": 0, "4": 1, "5": 1 },
        },
      });
    }
    if (path === "/garages/brake-point/reviews" || path === "/garages/brake-point/questions") {
      return route.fulfill({ json: { items: [], total: 0, limit: 10, offset: 0 } });
    }
    if (path === "/garages") {
      const category = url.searchParams.get("category");
      const items = GARAGES.filter((g) => !category || g.services[0]!.code === category);
      return route.fulfill({ json: { items, total: items.length, limit: 12, offset: 0 } });
    }
    return route.fulfill({ status: 404, json: { error: { code: "not_found", message: "", details: [], request_id: null } } });
  });
}

test("browse, filter by category and see garages on the map", async ({ page }) => {
  await fakeBackend(page);
  await page.goto("/garages");

  await expect(page.getByRole("article")).toHaveCount(2);
  await expect(page.getByText("2 garages found")).toBeVisible();

  await page.getByRole("button", { name: "Brakes" }).click();
  await expect(page).toHaveURL(/category=BRAKES/);
  await expect(page.getByRole("article")).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "Brake Point" })).toBeVisible();

  await page.getByRole("button", { name: "Map", exact: true }).click();
  const map = page.getByRole("region", { name: "Map of garages" });
  await expect(map).toBeVisible();
  await expect(map.locator(".mufta-pin")).toHaveCount(1);
  await expect(map.getByText("OpenStreetMap")).toBeVisible();

  await page.goBack();
  await expect(page).not.toHaveURL(/view=map/);
  await expect(page.getByRole("region", { name: "Map of garages" })).toHaveCount(0);
});

test("the home page search fills in the garage search", async ({ page }) => {
  await fakeBackend(page);
  await page.goto("/");

  await page.getByLabel("Garage name").fill("Brake");
  await page.getByRole("button", { name: "Find a garage" }).click();

  await expect(page).toHaveURL(/\/garages\?q=Brake$/);
  await expect(page.getByLabel("Search garages by name")).toHaveValue("Brake");
});

test("open a garage profile from the list", async ({ page }) => {
  await fakeBackend(page);
  await page.goto("/garages");

  await page.getByRole("link", { name: "View Brake Point" }).click();

  await expect(page).toHaveURL(/\/garages\/brake-point$/);
  await expect(page.getByRole("heading", { level: 1, name: "Brake Point" })).toBeVisible();
  await expect(page.getByText(/this garage is fictional/i)).toBeVisible();
  await expect(page.getByRole("img", { name: "Stacked tyres" })).toBeVisible();
  // The fake garage accepts requests, so "Request service" leads to a new request.
  await expect(page.getByRole("link", { name: "Request service" })).toHaveAttribute("href", "/requests/new");
  await expect(page.getByRole("region", { name: "Map showing Brake Point" }).locator(".mufta-pin")).toHaveCount(1);

  await page.getByRole("link", { name: "All garages" }).click();
  await expect(page).toHaveURL(/\/garages$/);
});
