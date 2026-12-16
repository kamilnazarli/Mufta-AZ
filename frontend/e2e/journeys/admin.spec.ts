import { expect, test } from "@playwright/test";

import { logIn, newSession, PASSWORD, testAdmin, uniqueEmail } from "./helpers";

/**
 * Garage onboarding from the web against the real backend: an admin creates a
 * garage with its owner account, gives it a service and verifies it; the garage
 * is listed and the owner fills in its profile and pauses new requests; the audit
 * log records each step; finally
 * the admin disables the owner, who is logged out at once.
 */
test("an admin onboards a garage from the web and can disable its owner", async ({ browser }) => {
  test.setTimeout(90_000);
  const admin = await newSession(browser);
  const owner = await newSession(browser);
  const name = `Web Usta ${Date.now().toString(36)}`;
  const ownerEmail = uniqueEmail("owner");
  // The journeys' database is kept between runs, so look for this run's entries only.
  const reason = `Journey test ${Date.now().toString(36)}`;

  // Admin: create the garage and its owner.
  const { email, password } = testAdmin();
  await logIn(admin, email, password);
  await admin.goto("/admin/garages");
  await admin.getByRole("link", { name: "New garage" }).click();
  await admin.getByLabel("Name", { exact: true }).fill(name);
  await admin.getByLabel("Address", { exact: true }).fill("Nizami küçəsi 5");
  await admin.getByLabel("District (optional)").fill("Səbail");
  await admin.getByLabel("Latitude").fill("40.3711");
  await admin.getByLabel("Longitude").fill("49.8370");
  await admin.getByLabel("Owner's full name").fill("Elçin Məmmədov");
  await admin.getByLabel("Owner's login email").fill(ownerEmail);
  await admin.getByLabel("Initial password").fill(PASSWORD);
  await admin.getByRole("button", { name: "Create garage" }).click();

  // The new garage's admin page: pending, with its owner.
  await expect(admin.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(admin.getByText("Pending", { exact: true })).toBeVisible();
  await expect(admin.getByText("Elçin Məmmədov")).toBeVisible();

  // Offer brakes, then verify.
  await admin.getByRole("checkbox", { name: "Brakes" }).check();
  await admin.getByRole("button", { name: "Save services" }).click();
  await expect(admin.getByText("Services saved").first()).toBeVisible();
  await admin.getByRole("button", { name: "Verify" }).click();
  await expect(admin.getByRole("link", { name: "Public page" })).toBeVisible();
  const history = admin.getByRole("listitem").filter({ hasText: "Leyla Admin" });
  await expect(history.filter({ hasText: "verified the garage" })).toBeVisible();
  await expect(history.filter({ hasText: "created the garage" })).toBeVisible();

  // Anyone can now find it.
  await owner.goto(`/garages?q=${encodeURIComponent(name)}`);
  await expect(owner.getByRole("link", { name: new RegExp(name) }).first()).toBeVisible();

  // Owner: log in with the password the admin set; the workspace opens on the garage.
  await logIn(owner, ownerEmail, PASSWORD);
  await owner.goto("/garage");
  await expect(owner).toHaveURL(/\/garage\/[0-9a-f-]{36}$/);
  await expect(owner.getByRole("heading", { level: 1, name: "Garage workspace" })).toBeVisible();

  // Owner: fill in the profile, set a starting price and pause new requests.
  await owner.getByRole("link", { name: "Garage profile" }).click();
  await owner.getByLabel("About the garage").fill("Brakes and suspension, Səbail.");
  await owner.getByLabel("Website").fill("https://web-usta.example.az");
  await owner.getByRole("button", { name: "Save profile" }).click();
  await expect(owner.getByText("Profile saved").first()).toBeVisible();
  await owner.getByLabel("Brakes starting price (AZN)").fill("40");
  await owner.getByRole("button", { name: "Save services" }).click();
  await expect(owner.getByText("Services saved").first()).toBeVisible();
  await owner.getByRole("button", { name: "Pause new requests" }).click();
  await expect(owner.getByText("New requests are paused.")).toBeVisible();
  await owner.getByRole("link", { name: "View public page" }).click();
  await expect(owner.getByText("Brakes and suspension, Səbail.")).toBeVisible();
  await expect(owner.getByText("This garage is not taking new requests at the moment.")).toBeVisible();
  await expect(owner.getByText(/40\s*AZN/).first()).toBeVisible();

  // Admin: disable the owner, with a reason.
  await admin.goto("/admin/users");
  await admin.getByLabel("Search by email or name").fill(ownerEmail);
  await admin.getByRole("button", { name: "Search" }).click();
  const row = admin.getByRole("article", { name: `Elçin Məmmədov (${ownerEmail})` });
  await row.getByRole("button", { name: "Disable" }).click();
  await admin.getByLabel("Reason").fill(reason);
  await admin.getByRole("button", { name: "Disable account" }).click();
  await expect(row.getByText("Disabled", { exact: true })).toBeVisible();

  // The owner is logged out at once.
  await owner.goto("/garage");
  await expect(owner).toHaveURL(/\/login$/);

  // Admin: add a service category; it is offered to customers at once. Hide it
  // again so the journeys' database keeps only the real categories.
  const code = `JOURNEY_${Date.now().toString(36).toUpperCase().replace(/[0-9]/g, "X")}`;
  const label = `Journey category ${code}`;
  await admin.goto("/admin/categories");
  await admin.getByLabel("Code").fill(code);
  await admin.getByLabel("English name").fill(label);
  await admin.getByLabel("Azerbaijani name").fill(`Səyahət ${code}`);
  await admin.getByRole("button", { name: "Add category" }).click();
  const category = admin.getByRole("article", { name: label });
  await expect(category).toContainText("Offered by 0 garages");
  await owner.goto("/garages");
  await expect(owner.getByRole("button", { name: label })).toBeVisible();
  await category.getByRole("button", { name: "Hide" }).click();
  await expect(category.getByText("Hidden", { exact: true })).toBeVisible();

  // The audit log has every step.
  await admin.goto("/admin/audit-log");
  const disabled = admin.getByRole("listitem").filter({ hasText: `“${reason}”` });
  await expect(disabled).toContainText("Leyla Admin disabled the account");
  await expect(admin.getByRole("link", { name: `Leyla Admin created the garage “${name}”` })).toBeVisible();
  // ... and the owner's own changes.
  await expect(admin.getByRole("link", { name: `Elçin Məmmədov paused new requests for “${name}”` })).toBeVisible();
  await expect(admin.getByRole("link", { name: `Elçin Məmmədov changed the profile of “${name}”` })).toBeVisible();
});
