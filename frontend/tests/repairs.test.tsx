import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Booking, GarageBrief, Photo, Quotation, RepairRequest } from "@/features/repairs/api";
import { previewTotal } from "@/features/repairs/quoteLines";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const money = (amount: string) => ({ amount, currency: "AZN" as const });
const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 20, offset: 0 });

const GARAGE: GarageBrief = {
  id: "g-1",
  slug: "usta-servis",
  name: "Usta Servis",
  city: "Baku",
  district: "Nəsimi",
  address_line: "1 Nizami St",
  phone: "+994501234567",
  email: null,
  latitude: 40.4,
  longitude: 49.86,
  rating: { average: 4.5, count: 12 },
  verification_status: "VERIFIED",
};

const REQUEST: RepairRequest = {
  id: "r-1",
  status: "OPEN",
  title: "Brakes squeal",
  symptoms: "Squealing when stopping at low speed.",
  category: { id: "c-1", code: "brakes", name_en: "Brakes", name_az: "Əyləc" },
  vehicle: { id: "v-1", make: "Toyota", model: "Corolla", year: 2015, plate_number: null },
  latitude: 40.4,
  longitude: 49.86,
  district: "Nəsimi",
  address_details: null,
  recipients: [GARAGE],
  live_quote_count: 1,
  created_at: "2026-12-12T08:00:00Z",
  updated_at: "2026-12-12T08:00:00Z",
  cancelled_at: null,
  photos: [],
};

const QUOTE: Quotation = {
  id: "q-1",
  repair_request_id: "r-1",
  garage: GARAGE,
  status: "SUBMITTED",
  price_type: "ESTIMATE",
  items: [
    { kind: "LABOR", description: "Replace pads", quantity: "1.00", unit_price: money("40.00"), line_total: money("40.00") },
    { kind: "PART", description: "Brake pads", quantity: "2.00", unit_price: money("30.00"), line_total: money("60.00") },
  ],
  labor_total: money("40.00"),
  parts_total: money("60.00"),
  diagnostic_total: money("0.00"),
  total: money("100.00"),
  estimated_duration_hours: 3,
  notes: null,
  appointment_options: ["2026-12-14T06:00:00Z", "2026-12-15T06:00:00Z"],
  created_at: "2026-12-12T09:00:00Z",
  decided_at: null,
  distance_km: 1.2,
};

function booking(overrides: Partial<Booking> = {}): Booking {
  return {
    id: "b-1",
    status: "IN_REPAIR",
    scheduled_for: "2026-12-14T06:00:00Z",
    created_at: "2026-12-12T10:00:00Z",
    done_marked_at: null,
    auto_confirm_at: null,
    completed_at: null,
    completion_source: null,
    request: {
      id: "r-1",
      title: "Brakes squeal",
      symptoms: "Squealing.",
      category: REQUEST.category,
      vehicle: REQUEST.vehicle,
      district: "Nəsimi",
      latitude: 40.4,
      longitude: 49.86,
      address_details: "12 Azadlıq Ave",
    },
    quotation: { ...QUOTE, status: "ACCEPTED" },
    garage: GARAGE,
    customer_name: "Kamal Aliyev",
    agreed_price: { quotation_total: money("100.00"), approved_extra: money("0.00"), total: money("100.00") },
    has_pending_proposal: false,
    events: [
      { from_status: null, to_status: "CONFIRMED", actor_role: "CUSTOMER", note: null, created_at: "2026-12-12T10:00:00Z" },
    ],
    progress: [],
    proposals: [],
    dispute: null,
    review: null,
    ...overrides,
  };
}

const asUser = (role: typeof USER.role = "CUSTOMER") => ({ "GET /auth/me": () => json({ ...USER, role }) });

const photo = (id: string): Photo => ({
  id,
  content_type: "image/jpeg",
  size_bytes: 1234,
  width: 640,
  height: 480,
  created_at: "2026-12-13T09:00:00Z",
  url: `/api/v1/attachments/${id}`,
});

const UPDATE = {
  id: "u-1",
  message: "Old pads removed.",
  author_name: "Usta R.",
  created_at: "2026-12-13T09:00:00Z",
  photos: [] as Photo[],
};

describe("customer requests", () => {
  it("lists requests with how many offers wait", async () => {
    fakeApi({ ...asUser(), "GET /repair-requests": () => json(page([REQUEST])) });
    renderApp("/requests");
    const link = await screen.findByRole("link", { name: /Brakes squeal/ });
    expect(link).toHaveAttribute("href", "/requests/r-1");
    expect(within(link).getByText("1 offer to compare")).toBeInTheDocument();
  });

  it("shows an empty state with a way to start", async () => {
    fakeApi({ ...asUser(), "GET /repair-requests": () => json(page([])) });
    renderApp("/requests");
    expect(await screen.findByText(/no repair requests yet/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Send your first request" })).toHaveAttribute("href", "/requests/new");
  });

  it("sends garage staff to their workspace", async () => {
    fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /users/me/garages": () => json([{ garage_id: "g-1", slug: "usta-servis", name: "Usta Servis", role: "OWNER" }]),
      "GET /garage/g-1/repair-requests": () => json(page([])),
    });
    renderApp("/requests");
    expect(await screen.findByRole("heading", { level: 1, name: "Garage workspace" })).toBeInTheDocument();
  });
});

describe("comparing and accepting offers", () => {
  it("shows itemized offers and books the chosen one with the chosen time", async () => {
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () => json([QUOTE]),
      "POST /repair-requests/r-1/quotations/q-1/accept": () => json(booking({ status: "CONFIRMED" }), 201),
      "GET /bookings/b-1": () => json(booking({ status: "CONFIRMED" })),
    });
    renderApp("/requests/r-1");

    const offer = await screen.findByRole("article", { name: "Offer from Usta Servis" });
    expect(within(offer).getByText("Brake pads")).toBeInTheDocument();
    expect(within(offer).getByText(/Estimate/)).toBeInTheDocument();
    expect(within(offer).getByText("Takes about 3 h")).toBeInTheDocument();

    fireEvent.click(within(offer).getByRole("button", { name: "Accept this offer" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/books the garage right away/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getAllByRole("radio")[1] as HTMLElement);
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept and book" }));

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/repair-requests/r-1/quotations/q-1/accept")).toHaveLength(1));
    const [init] = callsTo(fetchMock, "POST", "/repair-requests/r-1/quotations/q-1/accept");
    expect(JSON.parse(String(init?.body))).toEqual({ appointment: "2026-12-15T06:00:00Z" });
    expect(await screen.findByRole("heading", { level: 1, name: "Brakes squeal" })).toBeInTheDocument();
  });

  it("explains when another offer was accepted first", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () => json([QUOTE]),
      "POST /repair-requests/r-1/quotations/q-1/accept": () => apiError(409, "quote_already_accepted"),
    });
    renderApp("/requests/r-1");
    fireEvent.click(await screen.findByRole("button", { name: "Accept this offer" }));
    fireEvent.click(await screen.findByRole("button", { name: "Accept and book" }));
    expect(await screen.findByText("Another offer was already accepted for this request.")).toBeInTheDocument();
  });

  it("does not offer to accept an offer from a suspended garage", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () =>
        json([{ ...QUOTE, garage: { ...GARAGE, verification_status: "SUSPENDED" } }]),
    });
    renderApp("/requests/r-1");
    const offer = await screen.findByRole("article", { name: "Offer from Usta Servis" });
    expect(within(offer).getByText(/this offer can no longer be accepted/)).toBeInTheDocument();
    expect(within(offer).queryByRole("button", { name: "Accept this offer" })).not.toBeInTheDocument();
  });

  it("explains when the garage was suspended after the page loaded", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () => json([QUOTE]),
      "POST /repair-requests/r-1/quotations/q-1/accept": () => apiError(409, "garage_suspended"),
    });
    renderApp("/requests/r-1");
    fireEvent.click(await screen.findByRole("button", { name: "Accept this offer" }));
    fireEvent.click(await screen.findByRole("button", { name: "Accept and book" }));
    expect(await screen.findByText(/can no longer be booked. Choose another offer./)).toBeInTheDocument();
  });
});

describe("editing a request", () => {
  const fresh = { ...REQUEST, live_quote_count: 0 };

  it("sends only the changed text and shows the saved request", async () => {
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(fresh),
      "GET /repair-requests/r-1/quotations": () => json([]),
      "PATCH /repair-requests/r-1": () => json({ ...fresh, title: "Brakes squeal loudly" }),
    });
    renderApp("/requests/r-1");

    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Title"), { target: { value: "  Brakes squeal loudly " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Brakes squeal loudly" })).toBeInTheDocument();
    const [init] = callsTo(fetchMock, "PATCH", "/repair-requests/r-1");
    expect(JSON.parse(String(init?.body))).toEqual({ title: "Brakes squeal loudly" });
  });

  it("is not offered once a garage has sent an offer", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () => json([QUOTE]),
    });
    renderApp("/requests/r-1");
    await screen.findByRole("button", { name: "Cancel request" });
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("explains when an offer arrived meanwhile", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(fresh),
      "GET /repair-requests/r-1/quotations": () => json([]),
      "PATCH /repair-requests/r-1": () => apiError(409, "request_has_offers"),
    });
    renderApp("/requests/r-1");
    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
    fireEvent.change(await screen.findByLabelText("Problem"), { target: { value: "Grinding noise from the front left wheel." } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText(/can no longer be edited/)).toBeInTheDocument();
  });
});

describe("customer booking", () => {
  const proposal = {
    id: "p-1",
    status: "PENDING" as const,
    reason: "The brake discs are worn too.",
    items: [{ kind: "PART" as const, description: "Brake disc", quantity: "2.00", unit_price: money("45.00"), line_total: money("90.00") }],
    labor_total: money("0.00"),
    parts_total: money("90.00"),
    total: money("90.00"),
    created_at: "2026-12-13T08:00:00Z",
    decided_at: null,
    decision_note: null,
    photos: [],
  };

  it("asks the customer to approve extra work and shows the server's new total", async () => {
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /bookings/b-1": () => json(booking({ proposals: [proposal], has_pending_proposal: true })),
      "POST /bookings/b-1/additional-work/p-1/approve": () =>
        json(
          booking({
            proposals: [{ ...proposal, status: "APPROVED" }],
            agreed_price: { quotation_total: money("100.00"), approved_extra: money("90.00"), total: money("190.00") },
          }),
        ),
    });
    renderApp("/bookings/b-1");
    expect(await screen.findByText(/waits for your answer/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve extra work" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/up by/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/bookings/b-1/additional-work/p-1/approve")).toHaveLength(1));
    expect(await screen.findByText("190 AZN")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve extra work" })).not.toBeInTheDocument();
  });

  it("lets the customer report a problem instead of confirming", async () => {
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /bookings/b-1": () =>
        json(booking({ status: "AWAITING_CONFIRMATION", auto_confirm_at: "2026-12-16T08:00:00Z" })),
      "POST /bookings/b-1/dispute": () =>
        json(
          booking({
            status: "DISPUTED",
            dispute: {
              id: "d-1",
              booking_id: "b-1",
              status: "OPEN",
              reason: "Still squeals on the left.",
              resolution: null,
              resolution_note: null,
              created_at: "2026-12-13T09:00:00Z",
              resolved_at: null,
            },
          }),
        ),
    });
    renderApp("/bookings/b-1");
    expect(await screen.findByText(/marked completed on/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Report a problem" }));
    const dialog = await screen.findByRole("dialog");
    const send = within(dialog).getByRole("button", { name: "Send report" });
    expect(send).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("What is still wrong"), { target: { value: "Still squeals on the left." } });
    fireEvent.click(send);
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/bookings/b-1/dispute")).toHaveLength(1));
    expect(await screen.findByText("A Mufta.az admin is reviewing this.")).toBeInTheDocument();
  });
});

describe("booking photos", () => {
  it("shows progress and extra-work photos to the customer, without remove buttons", async () => {
    fakeApi({
      ...asUser(),
      "GET /bookings/b-1": () =>
        json(
          booking({
            progress: [{ ...UPDATE, photos: [photo("ph-1")] }],
            proposals: [
              {
                id: "p-1",
                status: "PENDING",
                reason: "The brake discs are worn too.",
                items: [{ kind: "PART", description: "Brake disc", quantity: "2.00", unit_price: money("45.00"), line_total: money("90.00") }],
                labor_total: money("0.00"),
                parts_total: money("90.00"),
                total: money("90.00"),
                created_at: "2026-12-13T10:00:00Z",
                decided_at: null,
                decision_note: null,
                photos: [photo("ph-2")],
              },
            ],
            has_pending_proposal: true,
          }),
        ),
    });
    renderApp("/bookings/b-1");
    const images = await screen.findAllByRole("img", { name: "Photo 1" });
    expect(images.map((i) => i.getAttribute("src")).sort()).toEqual(["/api/v1/attachments/ph-1", "/api/v1/attachments/ph-2"]);
    expect(screen.queryByRole("button", { name: "Remove photo 1" })).not.toBeInTheDocument();
  });

  it("posts a progress update, then uploads its photo to the new update", async () => {
    let current = booking();
    const fetchMock = fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /garage/g-1/bookings/b-1": () => json(current),
      "POST /garage/g-1/bookings/b-1/progress": () => {
        current = booking({ progress: [UPDATE] });
        return json(current, 201);
      },
      "POST /garage/g-1/bookings/b-1/progress/u-1/photos": () => {
        current = booking({ progress: [{ ...UPDATE, photos: [photo("ph-1")] }] });
        return json(photo("ph-1"), 201);
      },
    });
    renderApp("/garage/g-1/bookings/b-1");
    fireEvent.change(await screen.findByLabelText("Progress update for the customer"), { target: { value: "Old pads removed." } });
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    if (!input) throw new Error("no file input");
    fireEvent.change(input, { target: { files: [new File([new Uint8Array(2048)], "pads.jpg", { type: "image/jpeg" })] } });
    fireEvent.click(screen.getByRole("button", { name: "Post update" }));

    expect(await screen.findByRole("img", { name: "Photo 1" })).toHaveAttribute("src", "/api/v1/attachments/ph-1");
    expect(callsTo(fetchMock, "POST", "/garage/g-1/bookings/b-1/progress/u-1/photos")).toHaveLength(1);
  });

  it("lets the garage remove a progress photo until the booking is completed", async () => {
    let current = booking({ progress: [{ ...UPDATE, photos: [photo("ph-1")] }] });
    const fetchMock = fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /garage/g-1/bookings/b-1": () => json(current),
      "DELETE /garage/g-1/bookings/b-1/progress/u-1/photos/ph-1": () => {
        current = booking({ progress: [UPDATE] });
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/garage/g-1/bookings/b-1");
    fireEvent.click(await screen.findByRole("button", { name: "Remove photo 1" }));
    await waitFor(() => expect(screen.queryByRole("img", { name: "Photo 1" })).not.toBeInTheDocument());
    expect(callsTo(fetchMock, "DELETE", "/garage/g-1/bookings/b-1/progress/u-1/photos/ph-1")).toHaveLength(1);
  });

  it("shows completed bookings' photos as fixed", async () => {
    fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /garage/g-1/bookings/b-1": () =>
        json(booking({ status: "COMPLETED", progress: [{ ...UPDATE, photos: [photo("ph-1")] }] })),
    });
    renderApp("/garage/g-1/bookings/b-1");
    expect(await screen.findByRole("img", { name: "Photo 1" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Remove photo 1" })).not.toBeInTheDocument();
  });
});

describe("reviews", () => {
  it("asks for a review once completed and shows the posted review", async () => {
    const posted = {
      id: "rv-1",
      rating: 4,
      comment: "Quick and fair.",
      author_name: "Kamal A.",
      created_at: "2026-12-13T10:00:00Z",
      hidden: false,
    };
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /bookings/b-1": () => json(booking({ status: "COMPLETED" })),
      "POST /bookings/b-1/review": () => json(booking({ status: "COMPLETED", review: posted }), 201),
    });
    renderApp("/bookings/b-1");

    const post = await screen.findByRole("button", { name: "Post review" });
    expect(post).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: /Very good/ }));
    fireEvent.change(screen.getByLabelText("Comment (optional)"), { target: { value: " Quick and fair. " } });
    fireEvent.click(post);

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/bookings/b-1/review")).toHaveLength(1));
    const [init] = callsTo(fetchMock, "POST", "/bookings/b-1/review");
    expect(JSON.parse(String(init?.body))).toEqual({ rating: 4, comment: "Quick and fair." });
    expect(await screen.findByRole("heading", { name: "Your review" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "4 out of 5 stars" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Post review" })).not.toBeInTheDocument();
  });

  it("does not offer a review before the repair is completed", async () => {
    fakeApi({ ...asUser(), "GET /bookings/b-1": () => json(booking({ status: "IN_REPAIR" })) });
    renderApp("/bookings/b-1");
    expect(await screen.findByRole("heading", { level: 1, name: "Brakes squeal" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Post review" })).not.toBeInTheDocument();
  });
});

describe("garage workspace", () => {
  it("previews an offer total with exact decimal maths", () => {
    expect(previewTotal([{ quantity: "1.5", unit_price: "0.10" }, { quantity: "3", unit_price: "19.99" }])).toBe("60.12");
    expect(previewTotal([{ quantity: "1", unit_price: "abc" }])).toBeNull();
  });

  it("sends an itemized offer without a total", async () => {
    const garageRequest = {
      id: "r-1",
      status: "OPEN",
      title: "Brakes squeal",
      symptoms: "Squealing.",
      category: REQUEST.category,
      vehicle: REQUEST.vehicle,
      customer_name: "Kamal",
      approximate_latitude: 40.4,
      approximate_longitude: 49.86,
      district: "Nəsimi",
      distance_km: 2,
      created_at: "2026-12-12T08:00:00Z",
      my_quotation: null,
      photos: [],
    };
    const fetchMock = fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /garage/g-1/repair-requests/r-1": () => json(garageRequest),
      "POST /garage/g-1/repair-requests/r-1/quotations": () => json(QUOTE, 201),
    });
    renderApp("/garage/g-1/requests/r-1");
    fireEvent.change(await screen.findByLabelText("Description"), { target: { value: "Replace pads" } });
    fireEvent.change(screen.getByLabelText("Unit price"), { target: { value: "40.50" } });
    fireEvent.change(screen.getByLabelText("Estimated duration (hours)"), { target: { value: "3" } });
    expect(screen.getByText(/Estimated total: 40.50 AZN/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Send offer" }));

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/garage/g-1/repair-requests/r-1/quotations")).toHaveLength(1));
    const [init] = callsTo(fetchMock, "POST", "/garage/g-1/repair-requests/r-1/quotations");
    const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
    expect(body).toEqual({
      price_type: "ESTIMATE",
      items: [{ kind: "LABOR", description: "Replace pads", quantity: "1", unit_price: "40.50" }],
      estimated_duration_hours: 3,
      notes: null,
      appointment_options: [],
    });
    expect(body).not.toHaveProperty("total");
  });

  it("lists the garage's own offers with the request they answer", async () => {
    fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /garage/g-1/repair-requests": () => json(page([])),
      "GET /garage/g-1/quotations": () => json(page([{ ...QUOTE, request_title: "Brakes squeal" }])),
    });
    renderApp("/garage/g-1");
    fireEvent.click(await screen.findByRole("tab", { name: "My offers" }));
    const link = await screen.findByRole("link", { name: /Brakes squeal/ });
    expect(link).toHaveAttribute("href", "/garage/g-1/requests/r-1");
    expect(within(link).getByText("Offer sent")).toBeInTheDocument();
    expect(within(link).getByText(/^100\sAZN$/)).toBeInTheDocument();
  });

  it("cannot mark the repair done while extra work waits for the customer", async () => {
    fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /garage/g-1/bookings/b-1": () => json(booking({ has_pending_proposal: true })),
    });
    renderApp("/garage/g-1/bookings/b-1");
    expect(await screen.findByRole("button", { name: "Mark repair done" })).toBeDisabled();
    expect(screen.getByText(/Waiting for the customer to answer/)).toBeInTheDocument();
    // The garage sees the exact address once booked.
    expect(screen.getByText(/12 Azadlıq Ave/)).toBeInTheDocument();
  });
});

describe("admin disputes", () => {
  it("resolves a dispute with a note", async () => {
    const dispute = {
      id: "d-1",
      booking_id: "b-1",
      status: "OPEN" as const,
      reason: "Still squeals.",
      resolution: null,
      resolution_note: null,
      created_at: "2026-12-13T09:00:00Z",
      resolved_at: null,
    };
    let resolved = false;
    const fetchMock = fakeApi({
      ...asUser("ADMIN"),
      "GET /admin/disputes": (_init, url) =>
        json(page(url.searchParams.get("status") === "OPEN" && !resolved ? [{ dispute, booking: booking({ status: "DISPUTED" }) }] : [])),
      "POST /admin/disputes/d-1/resolve": () => {
        resolved = true;
        return json({ dispute: { ...dispute, status: "RESOLVED" }, booking: booking() });
      },
    });
    renderApp("/admin/disputes");
    fireEvent.click(await screen.findByRole("button", { name: "Send back to repair" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Decision note"), { target: { value: "Garage to recheck the left side." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Decide" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/disputes/d-1/resolve")).toHaveLength(1));
    const [init] = callsTo(fetchMock, "POST", "/admin/disputes/d-1/resolve");
    expect(JSON.parse(String(init?.body))).toEqual({ resolution: "BACK_TO_REPAIR", note: "Garage to recheck the left side." });
    expect(await screen.findByText("No open disputes.")).toBeInTheDocument();
  });
});
