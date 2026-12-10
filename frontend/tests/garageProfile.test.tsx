import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { GarageProfile, Question, Review } from "@/features/garages/api";
import { bakuWeekday, formatDate } from "@/features/garages/format";
import { formatPhone } from "@/features/garages/GarageProfilePage";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";
import type { Handler } from "./fakeApi";

// Leaflet cannot render in jsdom.
vi.mock("@/features/garages/GarageMap", () => ({
  default: ({ garages, label }: { garages: { name: string }[]; label: string }) => (
    <div role="region" aria-label={label}>
      {garages.map((g) => (
        <span key={g.name}>Marker: {g.name}</span>
      ))}
    </div>
  ),
}));

const SLUG = "nesimi-motor-klinika";
const ENGINE = { id: "c1", code: "ENGINE", name_en: "Engine", name_az: "Mühərrik" };
const BRAKES = { id: "c2", code: "BRAKES", name_en: "Brakes", name_az: "Əyləc sistemi" };

function profile(overrides: Partial<GarageProfile> = {}): GarageProfile {
  return {
    id: "g-1",
    slug: SLUG,
    name: "Nəsimi Motor Klinika",
    address_line: "Səməd Vurğun küç. 41",
    city: "Bakı",
    district: "Nəsimi r.",
    latitude: 40.385,
    longitude: 49.827,
    phone: "+994000000101",
    is_demo: true,
    is_verified: false,
    cover_photo: { url: "/demo/garages/workbench.jpg", alt: "Workbench" },
    rating: { average: 4.6, count: 5 },
    distance_km: null,
    services: [ENGINE, BRAKES],
    starting_price: { amount: "20.00", currency: "AZN" },
    is_open_now: true,
    description: "Engine diagnostics with a printed report.",
    email: "nesimi@mufta-demo.example",
    website: "https://nesimi.example",
    is_accepting_requests: true,
    photos: [
      { url: "/demo/garages/workbench.jpg", alt: "Workbench" },
      { url: "/demo/garages/engine-bay.jpg", alt: "Open engine bay" },
    ],
    service_prices: [
      { category: ENGINE, starting_price: { amount: "40.00", currency: "AZN" } },
      { category: BRAKES, starting_price: null },
    ],
    working_hours: [0, 1, 2, 3, 4].map((weekday) => ({ weekday, opens_at: "09:00:00", closes_at: "19:00:00" })),
    rating_breakdown: { "1": 0, "2": 0, "3": 0, "4": 2, "5": 3 },
    ...overrides,
  };
}

function review(n: number): Review {
  return {
    id: `r-${n}`,
    rating: 5,
    comment: `Review number ${n}`,
    author_name: `Author ${n}.`,
    is_demo: true,
    created_at: "2026-12-06T20:08:01Z",
  };
}

const OPEN_QUESTION: Question = {
  id: "q-1",
  question: "Do you fix hybrid batteries?",
  author_name: "Aysel M.",
  created_at: "2026-12-09T10:00:00Z",
  answer: null,
  answered_at: null,
};

function page<T>(items: T[], total = items.length, offset = 0) {
  return json({ items, total, limit: 10, offset });
}

function profileApi(handlers: Record<string, Handler> = {}) {
  return fakeApi({
    [`GET /garages/${SLUG}`]: () => json(profile()),
    [`GET /garages/${SLUG}/reviews`]: () => page([review(1)]),
    [`GET /garages/${SLUG}/questions`]: () => page([OPEN_QUESTION]),
    ...handlers,
  });
}

function section(name: string) {
  return within(screen.getByRole("region", { name }));
}

beforeEach(() => {
  document.cookie = "mufta_csrf=csrf-1; path=/";
});
afterEach(() => {
  document.cookie = "mufta_csrf=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

describe("Garage profile", () => {
  it("shows the garage's details, prices, hours and contacts", async () => {
    profileApi();
    renderApp(`/garages/${SLUG}`);

    expect(await screen.findByRole("heading", { level: 1, name: "Nəsimi Motor Klinika" })).toBeInTheDocument();
    expect(screen.getByText(/this garage is fictional/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Rated 4.6 out of 5 from 5 reviews")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Call +994 00 000 01 01" })).toHaveAttribute("href", "tel:+994000000101");
    expect(document.title).toBe("Nəsimi Motor Klinika | Mufta.az");

    const prices = section("Services and prices");
    expect(within(prices.getByRole("row", { name: /Engine/ })).getByText("40 AZN")).toBeInTheDocument();
    expect(within(prices.getByRole("row", { name: /Brakes/ })).getByText("On request")).toBeInTheDocument();

    const hours = section("Opening hours");
    expect(within(hours.getByText("Monday").closest("li")!).getByText("09:00–19:00")).toBeInTheDocument();
    expect(within(hours.getByText("Sunday").closest("li")!).getByText("Closed")).toBeInTheDocument();
    const today = hours.getAllByRole("listitem").filter((li) => li.getAttribute("aria-current") === "date");
    expect(today).toHaveLength(1);
    expect(today[0]).toHaveTextContent("Today");

    const location = section("Location");
    expect(await location.findByText("Marker: Nəsimi Motor Klinika")).toBeInTheDocument();
    expect(location.getByRole("link", { name: /get directions/i }).getAttribute("href")).toContain(
      "openstreetmap.org/directions",
    );

    const contact = section("Contact");
    expect(contact.getByRole("link", { name: "nesimi@mufta-demo.example" })).toHaveAttribute(
      "href",
      "mailto:nesimi@mufta-demo.example",
    );
    expect(contact.getByRole("link", { name: "nesimi.example" })).toHaveAttribute("rel", "noopener noreferrer nofollow");
  });

  it("keeps service requests switched off until they launch", async () => {
    profileApi();
    renderApp(`/garages/${SLUG}`);

    expect(await screen.findByRole("button", { name: "Request service" })).toBeDisabled();
    expect(screen.getByText(/coming soon/i)).toBeInTheDocument();
  });

  it("never links a website that is not http(s)", async () => {
    profileApi({ [`GET /garages/${SLUG}`]: () => json(profile({ website: "javascript:alert(1)" })) });
    renderApp(`/garages/${SLUG}`);

    const contact = within(await screen.findByRole("region", { name: "Contact" }));
    expect(contact.queryByText(/javascript/)).not.toBeInTheDocument();
  });

  it("says when hours and reviews are missing", async () => {
    profileApi({
      [`GET /garages/${SLUG}`]: () =>
        json(profile({ working_hours: [], rating: { average: null, count: 0 }, rating_breakdown: {} })),
      [`GET /garages/${SLUG}/reviews`]: () => page([]),
    });
    renderApp(`/garages/${SLUG}`);

    expect(await screen.findByText(/hours not listed\. call the garage/i)).toBeInTheDocument();
    expect(await screen.findByText(/reviews come from customers/i)).toBeInTheDocument();
  });

  it("pages through the photos", async () => {
    profileApi();
    renderApp(`/garages/${SLUG}`);

    const gallery = within(await screen.findByRole("group", { name: "Photos of Nəsimi Motor Klinika" }));
    expect(gallery.getByRole("img", { name: "Workbench" })).toBeInTheDocument();
    fireEvent.click(gallery.getByRole("button", { name: "Next photo" }));
    expect(gallery.getByRole("img", { name: "Open engine bay" })).toBeInTheDocument();
    expect(gallery.getByText("Photo 2 of 2")).toBeInTheDocument();
    fireEvent.click(gallery.getByRole("button", { name: "Show photo 1: Workbench" }));
    expect(gallery.getByRole("img", { name: "Workbench" })).toBeInTheDocument();
  });

  it("shows a not-found page for an unknown garage", async () => {
    fakeApi({ "GET /garages/nope": () => apiError(404, "not_found") });
    renderApp("/garages/nope");

    expect(await screen.findByRole("heading", { name: "Garage not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Browse garages" })).toHaveAttribute("href", "/garages");
  });

  it("offers a retry when loading fails", async () => {
    let fail = true;
    profileApi({ [`GET /garages/${SLUG}`]: () => (fail ? apiError(503, "unavailable") : json(profile())) });
    renderApp(`/garages/${SLUG}`);

    expect(await screen.findByText("This garage could not be loaded")).toBeInTheDocument();
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Nəsimi Motor Klinika" })).toBeInTheDocument();
  });
});

describe("Reviews", () => {
  it("shows the breakdown and loads more reviews", async () => {
    profileApi({
      [`GET /garages/${SLUG}/reviews`]: (_init, url) =>
        url.searchParams.get("offset") === "0" ? page([review(1)], 2) : page([review(2)], 2, 1),
    });
    renderApp(`/garages/${SLUG}`);

    const breakdown = within(await screen.findByRole("list", { name: "Reviews by stars" }));
    expect(breakdown.getByText("5 stars").closest("li")).toHaveTextContent("3 reviews");
    const reviews = await screen.findByRole("list", { name: "Reviews" });
    expect(within(reviews).getByText("Review number 1")).toBeInTheDocument();
    expect(within(reviews).getByText("Demo review")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Show more reviews (1 left)" }));

    expect(await within(reviews).findByText("Review number 2")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /show more reviews/i })).not.toBeInTheDocument();
  });
});

describe("Questions and answers", () => {
  it("asks visitors to log in before asking", async () => {
    profileApi();
    renderApp(`/garages/${SLUG}`);

    expect(await screen.findByRole("link", { name: "Log in to ask a question" })).toHaveAttribute("href", "/login");
    expect(await screen.findByText("Do you fix hybrid batteries?")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Answer" })).not.toBeInTheDocument();
  });

  it("lets a logged-in customer ask a question", async () => {
    const asked: Question = { ...OPEN_QUESTION, id: "q-2", question: "Is Saturday busy?", author_name: "Kamal A." };
    const api = profileApi({
      "GET /auth/me": () => json(USER),
      "GET /users/me/saved-garages": () => page([]),
      [`POST /garages/${SLUG}/questions`]: () => json(asked, 201),
    });
    renderApp(`/garages/${SLUG}`);

    const box = await screen.findByLabelText("Ask Nəsimi Motor Klinika a question");
    fireEvent.change(box, { target: { value: "Hi?" } });
    fireEvent.click(screen.getByRole("button", { name: "Post question" }));
    expect(await screen.findByText("Write at least 5 characters.")).toBeInTheDocument();
    expect(callsTo(api, "POST", `/garages/${SLUG}/questions`)).toHaveLength(0);

    fireEvent.change(box, { target: { value: "  Is Saturday busy?  " } });
    fireEvent.click(screen.getByRole("button", { name: "Post question" }));

    expect(await screen.findByText("Question posted")).toBeInTheDocument();
    const [call] = callsTo(api, "POST", `/garages/${SLUG}/questions`);
    expect(JSON.parse(String(call?.body))).toEqual({ question: "Is Saturday busy?" });
    expect(call?.headers).toMatchObject({ "X-CSRF-Token": "csrf-1" });
    const list = within(screen.getByRole("list", { name: "Questions" }));
    expect(list.getAllByRole("article")[0]).toHaveTextContent("Is Saturday busy?");
    expect(box).toHaveValue("");
  });

  it("shows the server's reason when a question is refused", async () => {
    profileApi({
      "GET /auth/me": () => json(USER),
      "GET /users/me/saved-garages": () => page([]),
      [`POST /garages/${SLUG}/questions`]: () => apiError(429, "rate_limited"),
    });
    renderApp(`/garages/${SLUG}`);

    fireEvent.change(await screen.findByLabelText("Ask Nəsimi Motor Klinika a question"), {
      target: { value: "Another question here" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Post question" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/too many attempts/i);
  });

  it("lets the garage's own staff answer", async () => {
    const staff = { ...USER, role: "GARAGE_STAFF" as const };
    const answered: Question = { ...OPEN_QUESTION, answer: "Yes, we do.", answered_at: "2026-12-10T09:00:00Z" };
    const api = profileApi({
      "GET /auth/me": () => json(staff),
      "GET /users/me/saved-garages": () => page([]),
      "GET /users/me/garages": () => json([{ garage_id: "g-1", slug: SLUG, name: "Nəsimi Motor Klinika", role: "OWNER" }]),
      [`POST /garages/${SLUG}/questions/q-1/answer`]: () => json(answered),
    });
    renderApp(`/garages/${SLUG}`);

    fireEvent.click(await screen.findByRole("button", { name: "Answer" }));
    fireEvent.change(screen.getByLabelText("Your answer as Nəsimi Motor Klinika"), {
      target: { value: "Yes, we do." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Post answer" }));

    expect(await screen.findByText("Answer from Nəsimi Motor Klinika")).toBeInTheDocument();
    expect(screen.getByText("Yes, we do.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit answer" })).toBeInTheDocument();
    expect(JSON.parse(String(callsTo(api, "POST", `/garages/${SLUG}/questions/q-1/answer`)[0]?.body))).toEqual({
      answer: "Yes, we do.",
    });
  });

  it("does not offer answering to staff of another garage", async () => {
    profileApi({
      "GET /auth/me": () => json({ ...USER, role: "GARAGE_STAFF" }),
      "GET /users/me/saved-garages": () => page([]),
      "GET /users/me/garages": () => json([{ garage_id: "g-9", slug: "other", name: "Other", role: "OWNER" }]),
    });
    renderApp(`/garages/${SLUG}`);

    expect(await screen.findByText("Do you fix hybrid batteries?")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Answer" })).not.toBeInTheDocument());
  });
});

describe("Formatting helpers", () => {
  it("finds today's weekday in Baku time (UTC+4)", () => {
    // Sunday 21:00 UTC is already Monday 01:00 in Baku.
    expect(bakuWeekday(new Date("2026-12-13T21:00:00Z"))).toBe(0);
    expect(bakuWeekday(new Date("2026-12-13T19:00:00Z"))).toBe(6);
  });

  it("dates reviews by the Baku calendar", () => {
    expect(formatDate("2026-12-06T21:30:00Z")).toBe("7 Dec 2026");
  });

  it("groups Azerbaijani phone numbers", () => {
    expect(formatPhone("+994501234567")).toBe("+994 50 123 45 67");
    expect(formatPhone("012 555 55 55")).toBe("012 555 55 55");
  });
});
