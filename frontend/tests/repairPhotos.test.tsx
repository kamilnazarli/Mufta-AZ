import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Photo, RepairRequest } from "@/features/repairs/api";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const asUser = (role: typeof USER.role = "CUSTOMER") => ({ "GET /auth/me": () => json({ ...USER, role }) });

const PHOTO: Photo = {
  id: "p-1",
  content_type: "image/jpeg",
  size_bytes: 1234,
  width: 640,
  height: 480,
  created_at: "2026-12-12T08:05:00Z",
  url: "/api/v1/attachments/p-1",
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
  recipients: [],
  live_quote_count: 0,
  created_at: "2026-12-12T08:00:00Z",
  updated_at: "2026-12-12T08:00:00Z",
  cancelled_at: null,
  photos: [PHOTO],
};

const jpeg = (name = "brakes.jpg", size = 2048) => new File([new Uint8Array(size)], name, { type: "image/jpeg" });

function chooseFiles(files: File[]) {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error("no file input");
  fireEvent.change(input, { target: { files } });
}

describe("photos on the customer's request", () => {
  it("shows the photos through the API address, which checks access", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () => json([]),
    });
    renderApp("/requests/r-1");
    const image = await screen.findByRole("img", { name: "Photo 1" });
    expect(image).toHaveAttribute("src", "/api/v1/attachments/p-1");
    expect(image.closest("a")).toHaveAttribute("href", "/api/v1/attachments/p-1");
  });

  it("uploads chosen photos one by one, then shows the saved request", async () => {
    let photos = [PHOTO];
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json({ ...REQUEST, photos }),
      "GET /repair-requests/r-1/quotations": () => json([]),
      "POST /repair-requests/r-1/photos": () => {
        const added = { ...PHOTO, id: `p-${photos.length + 1}`, url: `/api/v1/attachments/p-${photos.length + 1}` };
        photos = [...photos, added];
        return json(added, 201);
      },
    });
    renderApp("/requests/r-1");
    await screen.findByRole("button", { name: "Add photos" });
    chooseFiles([jpeg("a.jpg"), jpeg("b.png")]);

    expect(await screen.findByRole("img", { name: "Photo 3" })).toBeInTheDocument();
    const uploads = callsTo(fetchMock, "POST", "/repair-requests/r-1/photos");
    expect(uploads).toHaveLength(2);
    const body = uploads[0]?.body;
    expect(body).toBeInstanceOf(FormData);
    expect((body as FormData).get("file")).toBeInstanceOf(File);
    // The browser sets the multipart Content-Type itself; the CSRF header still goes along.
    const headers = uploads[0]?.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBeUndefined();
  });

  it("refuses files that are not photos or too large, without sending them", async () => {
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () => json([]),
    });
    renderApp("/requests/r-1");
    await screen.findByRole("button", { name: "Add photos" });
    chooseFiles([
      new File(["%PDF"], "invoice.pdf", { type: "application/pdf" }),
      jpeg("huge.jpg", 11 * 1024 * 1024),
    ]);
    expect(await screen.findByText("This file is not a JPEG, PNG or WebP photo.")).toBeInTheDocument();
    expect(screen.getByText(/at most 10 MB/)).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST", "/repair-requests/r-1/photos")).toHaveLength(0);
  });

  it("explains a refused upload", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json(REQUEST),
      "GET /repair-requests/r-1/quotations": () => json([]),
      "POST /repair-requests/r-1/photos": () => apiError(409, "request_has_offers"),
    });
    renderApp("/requests/r-1");
    await screen.findByRole("button", { name: "Add photos" });
    chooseFiles([jpeg()]);
    expect(await screen.findByText(/can no longer be edited/)).toBeInTheDocument();
  });

  it("removes a photo", async () => {
    let photos = [PHOTO];
    const fetchMock = fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json({ ...REQUEST, photos }),
      "GET /repair-requests/r-1/quotations": () => json([]),
      "DELETE /repair-requests/r-1/photos/p-1": () => {
        photos = [];
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/requests/r-1");
    fireEvent.click(await screen.findByRole("button", { name: "Remove photo 1" }));
    await waitFor(() => expect(screen.queryByRole("img", { name: "Photo 1" })).not.toBeInTheDocument());
    expect(callsTo(fetchMock, "DELETE", "/repair-requests/r-1/photos/p-1")).toHaveLength(1);
  });

  it("keeps photos fixed once a garage has sent an offer", async () => {
    fakeApi({
      ...asUser(),
      "GET /repair-requests/r-1": () => json({ ...REQUEST, live_quote_count: 1 }),
      "GET /repair-requests/r-1/quotations": () => json([]),
    });
    renderApp("/requests/r-1");
    expect(await screen.findByRole("img", { name: "Photo 1" })).toBeInTheDocument();
    expect(screen.getByText("Photos are fixed once a garage sends an offer.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add photos" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Remove photo 1" })).not.toBeInTheDocument();
  });
});

describe("photos for the garage", () => {
  it("shows the request's photos read-only", async () => {
    fakeApi({
      ...asUser("GARAGE_STAFF"),
      "GET /garage/g-1/repair-requests/r-1": () =>
        json({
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
          photos: [PHOTO],
        }),
    });
    renderApp("/garage/g-1/requests/r-1");
    const gallery = await screen.findByRole("list", { name: "Photos" });
    expect(within(gallery).getByRole("img", { name: "Photo 1" })).toHaveAttribute("src", PHOTO.url);
    expect(screen.queryByRole("button", { name: "Remove photo 1" })).not.toBeInTheDocument();
  });
});
