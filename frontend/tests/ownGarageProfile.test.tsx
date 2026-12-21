import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { OwnProfile } from "@/features/garages/ownProfileApi";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const GARAGE = "g-1";
const BASE = `/garage/${GARAGE}`;
const asStaff = { "GET /auth/me": () => json({ ...USER, role: "GARAGE_STAFF" }) };
const BRAKES = { id: "c-1", code: "BRAKES", name_en: "Brakes", name_az: "Əyləc" };
const ENGINE = { id: "c-2", code: "ENGINE", name_en: "Engine", name_az: "Mühərrik" };
const TYRES = { id: "c-3", code: "TYRES", name_en: "Tyres", name_az: "Təkər" };

const PROFILE: OwnProfile = {
  garage_id: GARAGE,
  slug: "nesimi-avto",
  name: "Nəsimi Avto",
  address_line: "Füzuli küç. 10",
  city: "Bakı",
  district: "Nəsimi",
  verification_status: "VERIFIED",
  is_demo: false,
  description: "Brakes since 2005.",
  phone: "+994501234567",
  email: null,
  website: null,
  is_accepting_requests: true,
  service_radius_km: 15,
  services: [
    { category: BRAKES, starting_price: { amount: "25.00", currency: "AZN" } },
    { category: ENGINE, starting_price: null },
  ],
  working_hours: [{ weekday: 0, opens_at: "09:00:00", closes_at: "18:00:00" }],
  photos: [],
  my_role: "OWNER",
  can_edit: true,
};

const PHOTO = {
  id: "p-1",
  content_type: "image/jpeg",
  size_bytes: 1234,
  width: 640,
  height: 480,
  created_at: "2026-12-19T08:05:00Z",
  url: "/api/v1/attachments/p-1",
};

function sent(fetchMock: ReturnType<typeof fakeApi>, method: string, path: string): unknown {
  const calls = callsTo(fetchMock, method, path);
  return JSON.parse(String(calls[calls.length - 1]?.body));
}

function api(profile: OwnProfile = PROFILE, extra: Parameters<typeof fakeApi>[0] = {}) {
  return fakeApi({
    ...asStaff,
    [`GET ${BASE}/profile`]: () => json(profile),
    "GET /service-categories": () => json([BRAKES, ENGINE, TYRES]),
    ...extra,
  });
}

describe("garage profile (workspace)", () => {
  it("is linked from the workspace", async () => {
    fakeApi({
      ...asStaff,
      [`GET ${BASE}/repair-requests`]: () => json({ items: [], total: 0, limit: 20, offset: 0 }),
    });
    renderApp(BASE);
    expect(await screen.findByRole("link", { name: "Garage profile" })).toHaveAttribute("href", `${BASE}/profile`);
  });

  it("shows the profile with name and location as read-only", async () => {
    api();
    renderApp(`${BASE}/profile`);
    expect(await screen.findByRole("heading", { name: "Garage profile" })).toBeInTheDocument();
    expect(screen.getByLabelText("About the garage")).toHaveValue("Brakes since 2005.");
    expect(screen.getByLabelText("Business phone")).toHaveValue("+994501234567");
    expect(screen.getByText(/To change the garage's name, address or map location/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Name/)).not.toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Monday" })).toBeChecked();
    expect(screen.getByLabelText("Monday closes")).toHaveValue("18:00");
    expect(screen.getByRole("checkbox", { name: "Sunday" })).not.toBeChecked();
    expect(await screen.findByLabelText("Brakes starting price (AZN)")).toHaveValue("25");
    expect(screen.getByLabelText("Engine starting price (AZN)")).toHaveValue("");
    expect(screen.getByRole("checkbox", { name: "Tyres" })).not.toBeChecked();
    expect(screen.getByRole("link", { name: "View public page" })).toHaveAttribute("href", "/garages/nesimi-avto");
  });

  it("saves description and contacts, clearing empty fields", async () => {
    const fetchMock = api(PROFILE, {
      [`PATCH ${BASE}/profile`]: () => json({ ...PROFILE, description: null, website: "https://avto.az" }),
    });
    renderApp(`${BASE}/profile`);
    fireEvent.change(await screen.findByLabelText("About the garage"), { target: { value: "  " } });
    fireEvent.change(screen.getByLabelText("Website"), { target: { value: " https://avto.az " } });
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText("Profile saved")).toBeInTheDocument();
    expect(sent(fetchMock, "PATCH", `${BASE}/profile`)).toEqual({
      description: null,
      phone: "+994501234567",
      email: null,
      website: "https://avto.az",
    });
  });

  it("checks contacts before sending", async () => {
    const fetchMock = api();
    renderApp(`${BASE}/profile`);
    fireEvent.change(await screen.findByLabelText("Business phone"), { target: { value: "050 123 45 67" } });
    fireEvent.change(screen.getByLabelText("Website"), { target: { value: "avto.az" } });
    expect(screen.getByText("Use the international format, e.g. +994501234567.")).toBeInTheDocument();
    expect(screen.getByText(/Start with https:\/\//)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText("Fix the marked fields first.")).toBeInTheDocument();
    expect(callsTo(fetchMock, "PATCH", `${BASE}/profile`)).toHaveLength(0);
  });

  it("pauses and resumes new requests", async () => {
    let accepting = true;
    const fetchMock = api(PROFILE, {
      [`PATCH ${BASE}/profile`]: (init) => {
        accepting = (JSON.parse(String(init.body)) as { is_accepting_requests: boolean }).is_accepting_requests;
        return json({ ...PROFILE, is_accepting_requests: accepting });
      },
    });
    renderApp(`${BASE}/profile`);
    fireEvent.click(await screen.findByRole("button", { name: "Pause new requests" }));
    expect(await screen.findByText("New requests are paused.")).toBeInTheDocument();
    expect(screen.getByText(/Offers you already sent and your bookings carry on/)).toBeInTheDocument();
    expect(sent(fetchMock, "PATCH", `${BASE}/profile`)).toEqual({ is_accepting_requests: false });
    fireEvent.click(screen.getByRole("button", { name: "Resume new requests" }));
    expect(await screen.findByText("Your garage is taking new requests.")).toBeInTheDocument();
    expect(accepting).toBe(true);
  });

  it("saves working hours and refuses a day that closes before it opens", async () => {
    const fetchMock = api(PROFILE, { [`PUT ${BASE}/working-hours`]: () => json(PROFILE) });
    renderApp(`${BASE}/profile`);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Saturday" }));
    fireEvent.change(screen.getByLabelText("Saturday opens"), { target: { value: "10:00" } });
    fireEvent.change(screen.getByLabelText("Saturday closes"), { target: { value: "08:00" } });
    expect(screen.getByText("Closing time must be after opening time.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save working hours" }));
    expect(await screen.findByText("Fix the marked days first.")).toBeInTheDocument();
    expect(callsTo(fetchMock, "PUT", `${BASE}/working-hours`)).toHaveLength(0);

    fireEvent.change(screen.getByLabelText("Saturday closes"), { target: { value: "15:00" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Monday" }));
    fireEvent.click(screen.getByRole("button", { name: "Save working hours" }));
    await waitFor(() => expect(callsTo(fetchMock, "PUT", `${BASE}/working-hours`)).toHaveLength(1));
    expect(sent(fetchMock, "PUT", `${BASE}/working-hours`)).toEqual({
      working_hours: [{ weekday: 5, opens_at: "10:00", closes_at: "15:00" }],
    });
  });

  it("saves services with starting prices and the radius", async () => {
    const fetchMock = api(PROFILE, { [`PUT ${BASE}/services`]: () => json(PROFILE) });
    renderApp(`${BASE}/profile`);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Engine" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Tyres" }));
    fireEvent.change(screen.getByLabelText("Tyres starting price (AZN)"), { target: { value: "12,5" } });
    fireEvent.change(screen.getByLabelText("Service radius (km)"), { target: { value: "8" } });
    fireEvent.click(screen.getByRole("button", { name: "Save services" }));
    expect(await screen.findByText("Services saved")).toBeInTheDocument();
    expect(sent(fetchMock, "PUT", `${BASE}/services`)).toEqual({
      services: [
        { category_code: "BRAKES", starting_price: "25" },
        { category_code: "TYRES", starting_price: "12.5" },
      ],
      service_radius_km: 8,
    });
  });

  it("refuses a bad price before sending and explains server errors", async () => {
    const fetchMock = api(PROFILE, { [`PUT ${BASE}/services`]: () => apiError(422, "unknown_category") });
    renderApp(`${BASE}/profile`);
    const price = await screen.findByLabelText("Brakes starting price (AZN)");
    fireEvent.change(price, { target: { value: "-5" } });
    fireEvent.click(screen.getByRole("button", { name: "Save services" }));
    expect(await screen.findByText("Fix the marked fields first.")).toBeInTheDocument();
    expect(callsTo(fetchMock, "PUT", `${BASE}/services`)).toHaveLength(0);

    fireEvent.change(price, { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Save services" }));
    expect(await screen.findByText(/no longer offered on Mufta.az/)).toBeInTheDocument();
  });

  it("is read-only for staff who are not the owner", async () => {
    api({ ...PROFILE, my_role: "STAFF", can_edit: false });
    renderApp(`${BASE}/profile`);
    expect(await screen.findByRole("note")).toHaveTextContent("Only the garage's owner can change the profile.");
    expect(screen.getByLabelText("About the garage")).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: "Monday" })).toBeDisabled();
    expect(await screen.findByRole("checkbox", { name: "Brakes" })).toBeDisabled();
    for (const name of ["Save profile", "Save working hours", "Save services", "Pause new requests"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("says the garage is not found for someone who does not work there", async () => {
    fakeApi({ ...asStaff, [`GET ${BASE}/profile`]: () => apiError(404, "not_found") });
    renderApp(`${BASE}/profile`);
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/does not exist or is not yours/)).toBeInTheDocument();
  });

  it("lets the owner add and remove photos", async () => {
    let photos: OwnProfile["photos"] = [];
    const fetchMock = api(PROFILE, {
      [`GET ${BASE}/profile`]: () => json({ ...PROFILE, photos }),
      [`POST ${BASE}/photos`]: () => {
        photos = [PHOTO];
        return json(PHOTO, 201);
      },
      [`DELETE ${BASE}/photos/p-1`]: () => {
        photos = [];
        return new Response(null, { status: 204 });
      },
    });
    renderApp(`${BASE}/profile`);
    await screen.findByRole("button", { name: "Add photos" });
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    fireEvent.change(input, { target: { files: [new File(["x"], "shop.jpg", { type: "image/jpeg" })] } });
    expect(await screen.findByRole("img", { name: "Photo 1" })).toHaveAttribute("src", PHOTO.url);
    expect((callsTo(fetchMock, "POST", `${BASE}/photos`)[0]?.body as FormData).get("file")).toBeInstanceOf(File);

    fireEvent.click(await screen.findByRole("button", { name: "Remove photo 1" }));
    expect(await screen.findByText("Photos of your workshop help customers choose your garage.")).toBeInTheDocument();
    expect(callsTo(fetchMock, "DELETE", `${BASE}/photos/p-1`)).toHaveLength(1);
  });

  it("shows photos read-only to other staff", async () => {
    api({ ...PROFILE, photos: [PHOTO], my_role: "STAFF", can_edit: false });
    renderApp(`${BASE}/profile`);
    expect(await screen.findByRole("img", { name: "Photo 1" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add photos" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Remove photo 1" })).not.toBeInTheDocument();
  });
});
