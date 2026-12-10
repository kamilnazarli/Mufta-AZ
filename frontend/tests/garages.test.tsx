import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { GarageCard } from "@/features/garages/api";

import { apiError, callsTo, fakeApi, json, queriesTo, renderApp, USER } from "./fakeApi";
import type { Handler } from "./fakeApi";

// Leaflet cannot render in jsdom: a stand-in lists what the map would show.
vi.mock("@/features/garages/GarageMap", () => ({
  default: ({
    garages,
    onPick,
    label,
  }: {
    garages: { name: string }[];
    onPick?: (point: { lat: number; lon: number }) => void;
    label: string;
  }) => (
    <div role="region" aria-label={label}>
      {garages.map((g) => (
        <span key={g.name}>Marker: {g.name}</span>
      ))}
      {onPick ? (
        <>
          <button type="button" onClick={() => onPick({ lat: 40.38, lon: 49.85 })}>
            Click map in Baku
          </button>
          <button type="button" onClick={() => onPick({ lat: 55.75, lon: 37.61 })}>
            Click map in Moscow
          </button>
        </>
      ) : null}
    </div>
  ),
}));

const CATEGORIES = [
  { id: "c1", code: "ENGINE", name_en: "Engine", name_az: "Mühərrik" },
  { id: "c2", code: "BRAKES", name_en: "Brakes", name_az: "Əyləc sistemi" },
];

function garage(overrides: Partial<GarageCard> = {}): GarageCard {
  return {
    id: "g-1",
    slug: "nesimi-motor-klinika",
    name: "Nəsimi Motor Klinika",
    address_line: "Səməd Vurğun küç. 41",
    city: "Bakı",
    district: "Nəsimi r.",
    latitude: 40.385,
    longitude: 49.827,
    phone: "+994000000101",
    is_demo: true,
    is_verified: false,
    cover_photo: { url: "/demo/garages/workshop.jpg", alt: "Workshop entrance" },
    rating: { average: 4.6, count: 5 },
    distance_km: null,
    services: [CATEGORIES[0]!],
    starting_price: { amount: "20.00", currency: "AZN" },
    is_open_now: true,
    ...overrides,
  };
}

const SECOND = garage({
  id: "g-2",
  slug: "yasamal-texnik-servis",
  name: "Yasamal Texnik Servis",
  is_demo: false,
  is_verified: true,
  rating: { average: null, count: 0 },
  starting_price: null,
  is_open_now: null,
  phone: null,
  services: [CATEGORIES[1]!],
});

function page(items: GarageCard[], total = items.length, offset = 0) {
  return json({ items, total, limit: 12, offset });
}

function garagesApi(handlers: Record<string, Handler> = {}) {
  return fakeApi({
    "GET /service-categories": () => json(CATEGORIES),
    "GET /garages/cities": () =>
      json([
        { city: "Bakı", garage_count: 7 },
        { city: "Gəncə", garage_count: 1 },
      ]),
    "GET /garages": () => page([garage(), SECOND]),
    ...handlers,
  });
}

type Geolocation = Pick<globalThis.Geolocation, "getCurrentPosition">;

function stubGeolocation(result: { lat: number; lon: number } | "denied") {
  const geolocation: Geolocation = {
    getCurrentPosition: (success, failure) => {
      if (result === "denied") {
        failure?.({ code: 1, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3, message: "" } as GeolocationPositionError);
      } else {
        success({ coords: { latitude: result.lat, longitude: result.lon } } as GeolocationPosition);
      }
    },
  };
  vi.stubGlobal("navigator", { ...navigator, geolocation });
}

async function cards() {
  const list = await screen.findByRole("list", { name: "Garages" });
  return within(list).getAllByRole("article");
}

beforeEach(() => {
  document.cookie = "mufta_csrf=csrf-1; path=/";
});
afterEach(() => {
  document.cookie = "mufta_csrf=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

describe("Garage list", () => {
  it("shows a card per garage with its key facts", async () => {
    garagesApi();
    renderApp("/garages");

    const [first, second] = await cards();
    const card = within(first!);
    expect(card.getByRole("heading", { name: "Nəsimi Motor Klinika" })).toBeInTheDocument();
    expect(card.getByText("Demo")).toBeInTheDocument();
    expect(card.getByLabelText("Rated 4.6 out of 5 from 5 reviews")).toBeInTheDocument();
    expect(card.getByText("Open now")).toBeInTheDocument();
    expect(card.getByText("20 AZN")).toBeInTheDocument();
    expect(card.getByRole("img", { name: "Workshop entrance" })).toBeInTheDocument();
    expect(card.getByRole("link", { name: "Call Nəsimi Motor Klinika" })).toHaveAttribute(
      "href",
      "tel:+994000000101",
    );
    expect(card.getByRole("link", { name: "View Nəsimi Motor Klinika" })).toHaveAttribute(
      "href",
      "/garages/nesimi-motor-klinika",
    );

    const other = within(second!);
    expect(other.getByText("Verified")).toBeInTheDocument();
    expect(other.queryByText("Demo")).not.toBeInTheDocument();
    expect(other.getByText("No reviews yet")).toBeInTheDocument();
    expect(other.getByText("Price on request")).toBeInTheDocument();
    expect(other.getByText("Hours not listed")).toBeInTheDocument();
    expect(screen.getByText("2 garages found")).toBeInTheDocument();
  });

  it("takes its filters from the address bar", async () => {
    const api = garagesApi();
    renderApp("/garages?q=nesimi&category=BRAKES&city=Gəncə&min_rating=4&sort=price");

    await cards();
    const query = queriesTo(api, "GET", "/garages").at(-1)!;
    expect(Object.fromEntries(query)).toMatchObject({
      q: "nesimi",
      category: "BRAKES",
      city: "Gəncə",
      min_rating: "4",
      sort: "price",
    });
    expect(screen.getByLabelText("Search garages by name")).toHaveValue("nesimi");
    expect(await screen.findByRole("button", { name: "Brakes" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("Sort by")).toHaveValue("price");
    expect(query.has("lat")).toBe(false);
  });

  it("ignores invalid filter values in the address", async () => {
    const api = garagesApi();
    renderApp("/garages?min_rating=7&sort=cheapest");

    await cards();
    const query = queriesTo(api, "GET", "/garages").at(-1)!;
    expect(query.get("sort")).toBe("rating");
    expect(query.has("min_rating")).toBe(false);
  });

  it("searches by name after a short pause", async () => {
    const api = garagesApi();
    renderApp("/garages");
    await cards();

    fireEvent.change(screen.getByLabelText("Search garages by name"), { target: { value: "  yasamal " } });

    await waitFor(() => expect(queriesTo(api, "GET", "/garages").at(-1)?.get("q")).toBe("yasamal"));
  });

  it("filters by category, city and rating", async () => {
    const api = garagesApi();
    renderApp("/garages");
    await cards();

    fireEvent.click(await screen.findByRole("button", { name: "Brakes" }));
    await waitFor(() => expect(queriesTo(api, "GET", "/garages").at(-1)?.get("category")).toBe("BRAKES"));

    await screen.findByRole("option", { name: "Gəncə (1)" });
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "Gəncə" } });
    await waitFor(() => expect(queriesTo(api, "GET", "/garages").at(-1)?.get("city")).toBe("Gəncə"));

    fireEvent.change(screen.getByLabelText("Rating"), { target: { value: "4.5" } });
    await waitFor(() => expect(queriesTo(api, "GET", "/garages").at(-1)?.get("min_rating")).toBe("4.5"));
  });

  it("shows an empty state that clears the filters", async () => {
    const api = garagesApi({
      "GET /garages": (_init, url) => (url.searchParams.has("q") ? page([]) : page([garage()])),
    });
    renderApp("/garages?q=nothing");

    expect(await screen.findByText("No garages match your filters")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));

    expect(await cards()).toHaveLength(1);
    expect(queriesTo(api, "GET", "/garages").at(-1)?.has("q")).toBe(false);
  });

  it("shows an error with a working retry", async () => {
    let fail = true;
    garagesApi({ "GET /garages": () => (fail ? apiError(503, "unavailable") : page([garage()])) });
    renderApp("/garages");

    expect(await screen.findByText("Garages could not be loaded")).toBeInTheDocument();
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await cards()).toHaveLength(1);
  });

  it("loads more garages on request", async () => {
    garagesApi({
      "GET /garages": (_init, url) =>
        url.searchParams.get("offset") === "0" ? page([garage()], 2) : page([SECOND], 2, 1),
    });
    renderApp("/garages");
    expect(await cards()).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: /show more garages \(1 left\)/i }));

    await waitFor(async () => expect(await cards()).toHaveLength(2));
    expect(screen.queryByRole("button", { name: /show more/i })).not.toBeInTheDocument();
  });
});

describe("Location and distance", () => {
  it("asks for a location before sorting by nearest", async () => {
    const api = garagesApi();
    renderApp("/garages?sort=distance");

    expect(await screen.findByText(/to sort by nearest, use your location/i)).toBeInTheDocument();
    await cards();
    expect(queriesTo(api, "GET", "/garages").at(-1)?.get("sort")).toBe("rating");
  });

  it("uses the device location to sort by distance", async () => {
    stubGeolocation({ lat: 40.4093, lon: 49.8671 });
    const api = garagesApi({
      "GET /garages": (_init, url) =>
        page([garage({ distance_km: url.searchParams.has("lat") ? 0.8 : null })]),
    });
    renderApp("/garages");
    await cards();

    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));

    expect(await screen.findByText("Using your location")).toBeInTheDocument();
    expect(await screen.findByText("800 m")).toBeInTheDocument();
    const query = queriesTo(api, "GET", "/garages").at(-1)!;
    expect([query.get("sort"), query.get("lat"), query.get("lon")]).toEqual([
      "distance",
      "40.40930",
      "49.86710",
    ]);
  });

  it("refuses a device location outside Azerbaijan", async () => {
    stubGeolocation({ lat: 59.3293, lon: 18.0686 });
    const api = garagesApi();
    renderApp("/garages");
    await cards();

    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/outside Azerbaijan/i);
    expect(queriesTo(api, "GET", "/garages").every((q) => !q.has("lat"))).toBe(true);
  });

  it("explains a blocked location and offers the map instead", async () => {
    stubGeolocation("denied");
    garagesApi();
    renderApp("/garages");
    await cards();

    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/pick your location on the map/i);
  });

  it("lets the visitor pick a location on the map", async () => {
    const api = garagesApi();
    renderApp("/garages");
    await cards();

    fireEvent.click(screen.getByRole("button", { name: "Pick on map" }));
    expect(await screen.findByText(/click the map where you are/i)).toBeInTheDocument();

    fireEvent.click(await screen.findByRole("button", { name: "Click map in Moscow" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/outside Azerbaijan/i);

    fireEvent.click(screen.getByRole("button", { name: "Click map in Baku" }));
    expect(await screen.findByText("Using the location you picked")).toBeInTheDocument();
    await waitFor(() => {
      const query = queriesTo(api, "GET", "/garages").at(-1)!;
      expect([query.get("sort"), query.get("lat")]).toEqual(["distance", "40.38000"]);
    });
  });
});

describe("Map view", () => {
  it("shows the matching garages on the map", async () => {
    const api = garagesApi();
    renderApp("/garages?view=map");

    const map = await screen.findByRole("region", { name: "Map of garages" });
    expect(await within(map).findByText("Marker: Nəsimi Motor Klinika")).toBeInTheDocument();
    expect(queriesTo(api, "GET", "/garages").at(-1)?.get("limit")).toBe("100");
  });
});

describe("Saving garages", () => {
  it("asks visitors to log in first", async () => {
    garagesApi();
    renderApp("/garages?category=BRAKES");

    const [first] = await cards();
    expect(within(first!).getByRole("link", { name: "Log in to save Nəsimi Motor Klinika" })).toHaveAttribute(
      "href",
      "/login",
    );
  });

  it("saves and unsaves for a logged-in user", async () => {
    const api = garagesApi({
      "GET /auth/me": () => json(USER),
      "GET /users/me/saved-garages": () => page([SECOND]),
      "PUT /users/me/saved-garages/g-1": () => new Response(null, { status: 204 }),
      "DELETE /users/me/saved-garages/g-2": () => new Response(null, { status: 204 }),
    });
    renderApp("/garages");

    const save = await screen.findByRole("button", { name: "Save Nəsimi Motor Klinika" });
    await waitFor(() => expect(save).toBeEnabled());
    expect(screen.getByRole("button", { name: "Remove Yasamal Texnik Servis from saved" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    fireEvent.click(save);
    expect(await screen.findByText("Saved Nəsimi Motor Klinika")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove Nəsimi Motor Klinika from saved" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(callsTo(api, "PUT", "/users/me/saved-garages/g-1")[0]?.headers).toMatchObject({
      "X-CSRF-Token": "csrf-1",
    });

    fireEvent.click(screen.getByRole("button", { name: "Remove Yasamal Texnik Servis from saved" }));
    expect(await screen.findByText("Removed Yasamal Texnik Servis from saved")).toBeInTheDocument();
  });

  it("undoes the heart when saving fails", async () => {
    garagesApi({
      "GET /auth/me": () => json(USER),
      "GET /users/me/saved-garages": () => page([]),
      "PUT /users/me/saved-garages/g-1": () => apiError(404, "not_found"),
    });
    renderApp("/garages");

    const save = await screen.findByRole("button", { name: "Save Nəsimi Motor Klinika" });
    await waitFor(() => expect(save).toBeEnabled());
    await act(async () => {
      fireEvent.click(save);
    });

    expect(await screen.findByText("Could not save the garage")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save Nəsimi Motor Klinika" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });
});
