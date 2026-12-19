import { expect, test } from "@playwright/test";

import { logIn, newSession, signUp, testGarage, uniqueEmail } from "./helpers";

// A 2×2 PNG; the backend re-encodes it, and the S3 server serves it back.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==",
  "base64",
);
const withPhotos = Boolean(process.env.E2E_S3_ENDPOINT_URL);

/** The photo really loaded (through the API's redirect to storage), not just an <img> tag. */
async function expectPhotoLoaded(page: import("@playwright/test").Page, name = "Photo 1") {
  const photo = page.getByRole("img", { name });
  await expect(photo).toBeVisible();
  await expect.poll(() => photo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(2);
}

/**
 * The core marketplace journey against the real backend, with a customer and the
 * test garage in separate browser sessions:
 * register → car → request → itemized offer → accept → repair with progress (and its
 * photo) and approved extra work → customer confirms → review.
 */
test("a customer gets a repair from request to review", async ({ browser }) => {
  test.setTimeout(120_000); // two users and about 40 steps
  const garage = testGarage();
  const customer = await newSession(browser);
  const workshop = await newSession(browser);
  const title = `Brakes squeal ${Date.now().toString(36)}`;

  // Customer: register and send a request with a new car to the test garage.
  await signUp(customer, "Leyla Mammadova", uniqueEmail("customer"));
  await customer.goto("/requests/new");
  await customer.getByLabel("Make").fill("Toyota");
  await customer.getByLabel("Model").fill("Corolla");
  await customer.getByLabel("Year").fill("2016");
  await customer.getByRole("button", { name: "Save car" }).click();
  await expect(customer.getByRole("combobox", { name: "Car", exact: true })).toHaveValue(/.+/);

  await customer.getByLabel("Service").selectOption({ label: "Brakes" });
  await customer.getByLabel("Short title").fill(title);
  await customer.getByLabel("Describe the problem").fill("Squealing from the front wheels when braking at low speed.");
  if (withPhotos) {
    await customer.locator('input[type="file"]').setInputFiles({ name: "brakes.png", mimeType: "image/png", buffer: PNG });
    await expect(customer.getByRole("list", { name: "Chosen photos" }).getByRole("listitem")).toHaveCount(1);
  }
  await customer.getByRole("button", { name: "Use my location" }).click();
  await expect(customer.getByText(/Location set/)).toBeVisible();
  await customer.getByLabel("District").fill("Nəsimi");
  await customer.getByRole("button", { name: "Find garages near this location" }).click();
  await customer.getByRole("checkbox", { name: new RegExp(garage.name) }).check();
  await customer.getByRole("button", { name: "Send request to 1 garage" }).click();
  await expect(customer.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await expect(customer.getByText("Waiting for offers")).toBeVisible();
  if (withPhotos) await expectPhotoLoaded(customer);

  // Garage: find the request and send an itemized offer.
  await logIn(workshop, garage.email, garage.password);
  await workshop.goto("/garage");
  await workshop.getByRole("link", { name: new RegExp(title) }).click();
  if (withPhotos) await expectPhotoLoaded(workshop);
  const offer = workshop.locator("form").filter({ hasText: "Itemized price" });
  await offer.getByLabel("Description").fill("Replace front brake pads");
  await offer.getByLabel("Qty").fill("1");
  await offer.getByLabel("Unit price").fill("40.00");
  await offer.getByRole("button", { name: "Add line" }).click();
  await offer.getByLabel("Description").nth(1).fill("Front brake pad set");
  await offer.getByLabel("Qty").nth(1).fill("1");
  await offer.getByLabel("Unit price").nth(1).fill("85.00");
  await offer.getByLabel("Estimated duration (hours)").fill("3");
  await offer.getByRole("button", { name: "Send offer" }).click();
  await expect(workshop.getByText("Offer sent", { exact: true }).first()).toBeVisible();

  // Customer: the offer shows the server-calculated total; accept it.
  await customer.reload();
  const card = customer.getByRole("article", { name: `Offer from ${garage.name}` });
  await expect(card).toContainText(/Total\s*125\sAZN/);
  await card.getByRole("button", { name: "Accept this offer" }).click();
  await customer.getByRole("button", { name: "Accept and book" }).click();
  await expect(customer).toHaveURL(/\/bookings\//); // accepting opens the booking

  // Garage: start the repair, post progress, propose extra work.
  await workshop.goto("/garage");
  await workshop.getByRole("tab", { name: "Bookings" }).click();
  await workshop.getByRole("link", { name: new RegExp(title) }).click();
  await workshop.getByRole("button", { name: "Start repair" }).click();
  await expect(workshop.getByRole("button", { name: "Mark repair done" })).toBeVisible();
  await workshop.getByLabel("Progress update for the customer").fill("Wheels are off, pads are worn down.");
  if (withPhotos) {
    await workshop.locator('input[type="file"]').setInputFiles({ name: "pads.png", mimeType: "image/png", buffer: PNG });
  }
  await workshop.getByRole("button", { name: "Post update" }).click();
  if (withPhotos) await expectPhotoLoaded(workshop); // the progress photo, on the new update
  await workshop.getByRole("button", { name: "Propose extra work" }).click();
  const proposal = workshop.getByRole("dialog");
  await proposal.getByLabel("Why is it needed").fill("The front discs are scored and must be replaced too.");
  await proposal.getByLabel("Description").fill("Front brake disc");
  await proposal.getByLabel("Qty").fill("2");
  await proposal.getByLabel("Unit price").fill("60.00");
  await proposal.getByRole("button", { name: "Send to customer" }).click();
  await expect(workshop.getByText("Waiting for the customer to answer your extra-work proposal.")).toBeVisible();
  await expect(workshop.getByRole("button", { name: "Mark repair done" })).toBeDisabled();

  // Customer: sees the progress and approves the extra work.
  await customer.reload();
  await expect(customer.getByText("Wheels are off, pads are worn down.")).toBeVisible();
  if (withPhotos) await expectPhotoLoaded(customer);
  await expect(customer.getByText(/^120\sAZN$/).first()).toBeVisible();
  await customer.getByRole("button", { name: "Approve extra work" }).click();
  await customer.getByRole("dialog").getByRole("button", { name: "Approve" }).click();
  await expect(customer.getByRole("heading", { name: "Earlier extra-work proposals" })).toBeVisible();

  // Garage: finishes the repair.
  await workshop.reload();
  await workshop.getByRole("button", { name: "Mark repair done" }).click();
  await expect(workshop.getByText("Waiting for the customer to confirm the repair is done.")).toBeVisible();

  // Customer: confirms and reviews.
  await customer.reload();
  await customer.getByRole("button", { name: "Confirm repair is done" }).click();
  await customer.getByRole("dialog").getByRole("button", { name: "Confirm" }).click();
  // The radio is visually hidden; people click its label.
  await customer.locator("label").filter({ hasText: "Excellent" }).click();
  await expect(customer.getByLabel("Excellent")).toBeChecked();
  await customer.getByLabel("Comment (optional)").fill("Quick and honest, explained the extra work.");
  await customer.getByRole("button", { name: "Post review" }).click();
  await expect(customer.getByRole("heading", { name: "Your review" })).toBeVisible();

  // Garage: the booking is closed and shows the review.
  await workshop.reload();
  await expect(workshop.getByRole("heading", { name: "Repair completed" })).toBeVisible();
  await expect(workshop.getByText("Quick and honest, explained the extra work.")).toBeVisible();
});

/** The garage's owner uploads a photo; a visitor who is not logged in sees it. */
test("a garage's photo is public on its page and in the search", async ({ browser }) => {
  test.skip(!withPhotos, "needs photo storage (E2E_S3_ENDPOINT_URL)");
  const garage = testGarage();
  const owner = await newSession(browser);
  const visitor = await newSession(browser);

  await logIn(owner, garage.email, garage.password);
  await owner.goto("/garage");
  await owner.getByRole("link", { name: "Garage profile" }).click();
  await owner.locator('input[type="file"]').setInputFiles({ name: "shop.png", mimeType: "image/png", buffer: PNG });
  await expectPhotoLoaded(owner);
  const page = await owner.getByRole("link", { name: "View public page" }).getAttribute("href");

  await visitor.goto(page!);
  await expectPhotoLoaded(visitor, garage.name);
  await visitor.goto(`/garages?q=${encodeURIComponent(garage.name)}`);
  await expectPhotoLoaded(visitor, garage.name);
});
