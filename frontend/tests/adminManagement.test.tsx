import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AdminGarage, AdminUser, AuditEntry } from "@/features/admin/api";
import { describeAuditEntry } from "@/features/admin/auditEntry";

import { apiError, callsTo, fakeApi, json, queriesTo, renderApp, USER } from "./fakeApi";

// Leaflet cannot render in jsdom: a stand-in offers a click in Baku.
vi.mock("@/features/garages/GarageMap", () => ({
  default: ({ onPick, label }: { onPick?: (point: { lat: number; lon: number }) => void; label: string }) => (
    <div role="region" aria-label={label}>
      {onPick ? (
        <button type="button" onClick={() => onPick({ lat: 40.3711, lon: 49.837 })}>
          Click map in Baku
        </button>
      ) : null}
    </div>
  ),
}));

afterEach(() => vi.unstubAllGlobals());

const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 20, offset: 0 });
const asAdmin = { "GET /auth/me": () => json({ ...USER, role: "ADMIN" }) };
const NO_HISTORY = { "GET /admin/audit-log": () => json(page([])) };
const CATEGORIES = [
  { id: "c-1", code: "BRAKES", name_en: "Brakes", name_az: "Əyləc" },
  { id: "c-2", code: "TYRES", name_en: "Tyres", name_az: "Təkər" },
];

const GARAGE: AdminGarage = {
  id: "g-1",
  slug: "yeni-usta",
  name: "Yeni Usta",
  description: null,
  phone: "+994501112233",
  email: null,
  website: null,
  address_line: "Nizami küç. 5",
  city: "Bakı",
  district: "Səbail",
  latitude: 40.3711,
  longitude: 49.837,
  service_radius_km: 15,
  verification_status: "PENDING",
  is_demo: false,
  is_accepting_requests: true,
  created_at: "2026-12-16T09:00:00Z",
  category_codes: ["BRAKES"],
  members: [{ user_id: "u-9", full_name: "Elçin Məmmədov", role: "OWNER" }],
  photos: [],
};

const CUSTOMER: AdminUser = {
  id: "u-1",
  email: "aysel@example.az",
  full_name: "Aysel Məmmədova",
  phone: null,
  role: "CUSTOMER",
  preferred_language: "az",
  is_active: true,
  created_at: "2026-12-10T09:00:00Z",
  last_seen_at: "2026-12-16T08:00:00Z",
};

function body(fetchMock: ReturnType<typeof fakeApi>, method: string, path: string): unknown {
  const [init] = callsTo(fetchMock, method, path);
  return JSON.parse(String(init?.body));
}

describe("admin garages", () => {
  it("lists garages and filters by status", async () => {
    const fetchMock = fakeApi({ ...asAdmin, "GET /admin/garages": () => json(page([GARAGE])) });
    renderApp("/admin/garages");

    const link = await screen.findByRole("link", { name: /Yeni Usta/ });
    expect(link).toHaveAttribute("href", "/admin/garages/g-1");
    expect(within(link).getByText("Pending")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "SUSPENDED" } });
    fireEvent.change(screen.getByLabelText("Search by name"), { target: { value: " usta " } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => {
      const last = queriesTo(fetchMock, "GET", "/admin/garages").at(-1);
      expect(last?.get("status")).toBe("SUSPENDED");
      expect(last?.get("q")).toBe("usta");
    });
  });

  it("shows an empty state", async () => {
    fakeApi({ ...asAdmin, "GET /admin/garages": () => json(page([])) });
    renderApp("/admin/garages");
    expect(await screen.findByText("No garages match.")).toBeInTheDocument();
  });

  it("creates a garage with its owner and opens it", async () => {
    const fetchMock = fakeApi({
      ...asAdmin,
      ...NO_HISTORY,
      "POST /admin/garages": () => json(GARAGE, 201),
      "GET /admin/garages/g-1": () => json(GARAGE),
      "GET /service-categories": () => json(CATEGORIES),
    });
    renderApp("/admin/garages/new");

    fireEvent.change(await screen.findByLabelText("Name"), { target: { value: " Yeni Usta " } });
    fireEvent.change(screen.getByLabelText("Address"), { target: { value: "Nizami küç. 5" } });
    fireEvent.change(screen.getByLabelText("Business phone (optional)"), { target: { value: "+994501112233" } });
    fireEvent.click(screen.getByRole("button", { name: "Click map in Baku" }));
    fireEvent.change(screen.getByLabelText("Owner's full name"), { target: { value: "Elçin Məmmədov" } });
    fireEvent.change(screen.getByLabelText("Owner's login email"), { target: { value: "owner@yeni.example" } });
    fireEvent.change(screen.getByLabelText("Initial password"), { target: { value: "correct horse battery" } });
    fireEvent.click(screen.getByRole("button", { name: "Create garage" }));

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/garages")).toHaveLength(1));
    expect(body(fetchMock, "POST", "/admin/garages")).toEqual({
      name: "Yeni Usta",
      phone: "+994501112233",
      address_line: "Nizami küç. 5",
      city: "Bakı",
      latitude: 40.3711,
      longitude: 49.837,
      owner: { email: "owner@yeni.example", full_name: "Elçin Məmmədov", password: "correct horse battery" },
    });
    expect(await screen.findByRole("heading", { level: 1, name: "Yeni Usta" })).toBeInTheDocument();
  });

  it("refuses a location outside Azerbaijan before sending", async () => {
    const fetchMock = fakeApi({ ...asAdmin });
    renderApp("/admin/garages/new");
    fireEvent.change(await screen.findByLabelText("Latitude"), { target: { value: "55.75" } });
    fireEvent.change(screen.getByLabelText("Longitude"), { target: { value: "37.61" } });
    expect(screen.getByText("That location is outside Azerbaijan.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Create garage" }));
    expect(await screen.findByText(/Pick the garage's location in Azerbaijan/)).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST", "/admin/garages")).toHaveLength(0);
  });

  it("explains a taken owner email", async () => {
    fakeApi({ ...asAdmin, "POST /admin/garages": () => apiError(409, "email_taken") });
    renderApp("/admin/garages/new");
    fireEvent.change(await screen.findByLabelText("Latitude"), { target: { value: "40.4" } });
    fireEvent.change(screen.getByLabelText("Longitude"), { target: { value: "49.8" } });
    fireEvent.click(screen.getByRole("button", { name: "Create garage" }));
    expect(await screen.findByText("Another account already uses this owner email.")).toBeInTheDocument();
  });

  it("verifies, suspends with a reason and saves services", async () => {
    let current = GARAGE;
    const fetchMock = fakeApi({
      ...asAdmin,
      ...NO_HISTORY,
      "GET /admin/garages/g-1": () => json(current),
      "GET /service-categories": () => json(CATEGORIES),
      "POST /admin/garages/g-1/verify": () => json((current = { ...current, verification_status: "VERIFIED" })),
      "POST /admin/garages/g-1/suspend": () => json((current = { ...current, verification_status: "SUSPENDED" })),
      "PUT /admin/garages/g-1/services": () => json((current = { ...current, category_codes: ["BRAKES", "TYRES"] })),
    });
    renderApp("/admin/garages/g-1");

    expect(await screen.findByText("Elçin Məmmədov")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Verify" }));
    expect(await screen.findByRole("link", { name: "Public page" })).toHaveAttribute("href", "/garages/yeni-usta");
    expect(screen.queryByRole("button", { name: "Verify" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Tyres"));
    fireEvent.change(screen.getByLabelText("Service radius (km)"), { target: { value: "25" } });
    fireEvent.click(screen.getByRole("button", { name: "Save services" }));
    await waitFor(() => expect(callsTo(fetchMock, "PUT", "/admin/garages/g-1/services")).toHaveLength(1));
    expect(body(fetchMock, "PUT", "/admin/garages/g-1/services")).toEqual({
      category_codes: ["BRAKES", "TYRES"],
      service_radius_km: 25,
    });

    fireEvent.click(screen.getByRole("button", { name: "Suspend" }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Suspend garage" });
    expect(confirm).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: " Fake licence " } });
    fireEvent.click(confirm);
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/garages/g-1/suspend")).toHaveLength(1));
    expect(body(fetchMock, "POST", "/admin/garages/g-1/suspend")).toEqual({ reason: "Fake licence" });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getAllByText("Suspended").length).toBeGreaterThan(0);
  });

  it("removes a garage's photo with a reason", async () => {
    const photo = {
      id: "p-1",
      content_type: "image/jpeg",
      size_bytes: 1234,
      width: 640,
      height: 480,
      created_at: "2026-12-19T08:05:00Z",
      url: "/api/v1/attachments/p-1",
    };
    const fetchMock = fakeApi({
      ...asAdmin,
      ...NO_HISTORY,
      "GET /admin/garages/g-1": () => json({ ...GARAGE, photos: [photo] }),
      "GET /service-categories": () => json(CATEGORIES),
      "POST /admin/garages/g-1/photos/p-1/remove": () => json(GARAGE),
    });
    renderApp("/admin/garages/g-1");
    fireEvent.click(await screen.findByRole("button", { name: "Remove photo 1" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "Not this garage" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove photo" }));
    expect(await screen.findByText("No photos yet")).toBeInTheDocument();
    expect(body(fetchMock, "POST", "/admin/garages/g-1/photos/p-1/remove")).toEqual({ reason: "Not this garage" });
  });

  it("checks the service radius before sending", async () => {
    const fetchMock = fakeApi({
      ...asAdmin,
      ...NO_HISTORY,
      "GET /admin/garages/g-1": () => json(GARAGE),
      "GET /service-categories": () => json(CATEGORIES),
    });
    renderApp("/admin/garages/g-1");
    fireEvent.change(await screen.findByLabelText("Service radius (km)"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Save services" }));
    expect(await screen.findByText("The service radius must be more than 0 and at most 500 km.")).toBeInTheDocument();
    expect(callsTo(fetchMock, "PUT", "/admin/garages/g-1/services")).toHaveLength(0);
  });

  it("shows when a demo garage cannot be verified", async () => {
    fakeApi({
      ...asAdmin,
      ...NO_HISTORY,
      "GET /admin/garages/g-1": () => json(GARAGE),
      "GET /service-categories": () => json(CATEGORIES),
      "POST /admin/garages/g-1/verify": () => apiError(409, "demo_garage"),
    });
    renderApp("/admin/garages/g-1");
    fireEvent.click(await screen.findByRole("button", { name: "Verify" }));
    expect(await screen.findByText("Demo garages cannot be verified.")).toBeInTheDocument();
  });

  it("shows a missing garage", async () => {
    fakeApi({ ...asAdmin, "GET /admin/garages/nope": () => apiError(404, "not_found") });
    renderApp("/admin/garages/nope");
    expect(await screen.findByText("This page does not exist or is not yours.")).toBeInTheDocument();
  });

  it("sends other roles away", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/admin/garages");
    await waitFor(() => expect(screen.queryByRole("heading", { level: 1, name: "Garages" })).not.toBeInTheDocument());
  });
});

describe("admin users", () => {
  it("disables an account with a reason and enables it again", async () => {
    let current = CUSTOMER;
    const fetchMock = fakeApi({
      ...asAdmin,
      "GET /admin/users": () => json(page([current, { ...CUSTOMER, id: "u-2", email: "boss@example.az", full_name: "Boss", role: "ADMIN" }])),
      "POST /admin/users/u-1/disable": () => json((current = { ...current, is_active: false, last_seen_at: null })),
      "POST /admin/users/u-1/enable": () => json((current = { ...current, is_active: true })),
    });
    renderApp("/admin/users");

    const admin = await screen.findByRole("article", { name: "Boss (boss@example.az)" });
    expect(within(admin).queryByRole("button", { name: "Disable" })).not.toBeInTheDocument();

    const row = screen.getByRole("article", { name: "Aysel Məmmədova (aysel@example.az)" });
    fireEvent.click(within(row).getByRole("button", { name: "Disable" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "Fraudulent requests" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Disable account" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/users/u-1/disable")).toHaveLength(1));
    expect(body(fetchMock, "POST", "/admin/users/u-1/disable")).toEqual({ reason: "Fraudulent requests" });

    const updated = await screen.findByRole("article", { name: "Aysel Məmmədova (aysel@example.az)" });
    expect(await within(updated).findByText("Disabled")).toBeInTheDocument();
    fireEvent.click(within(updated).getByRole("button", { name: "Enable" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/users/u-1/enable")).toHaveLength(1));
    expect(await within(updated).findByRole("button", { name: "Disable" })).toBeInTheDocument();
  });

  it("filters by role and account state", async () => {
    const fetchMock = fakeApi({ ...asAdmin, "GET /admin/users": () => json(page([])) });
    renderApp("/admin/users");
    expect(await screen.findByText("No users match.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Role"), { target: { value: "GARAGE_STAFF" } });
    fireEvent.change(screen.getByLabelText("Account"), { target: { value: "false" } });
    await waitFor(() => {
      const last = queriesTo(fetchMock, "GET", "/admin/users").at(-1);
      expect(last?.get("role")).toBe("GARAGE_STAFF");
      expect(last?.get("active")).toBe("false");
    });
  });

  it("shows a load error", async () => {
    fakeApi({ ...asAdmin, "GET /admin/users": () => apiError(403, "forbidden") });
    renderApp("/admin/users");
    expect(await screen.findByText("Your account cannot do this.")).toBeInTheDocument();
  });
});

describe("audit log", () => {
  const ENTRY: AuditEntry = {
    id: "a-1",
    actor_id: "admin-1",
    actor_name: "Leyla Admin",
    action: "garage.suspended",
    entity_type: "garage",
    entity_id: "g-1",
    details: { from: "VERIFIED", to: "SUSPENDED", reason: "Fake licence" },
    created_at: "2026-12-16T10:00:00Z",
  };

  it("lists entries with links and filters by type", async () => {
    const fetchMock = fakeApi({ ...asAdmin, "GET /admin/audit-log": () => json(page([ENTRY])) });
    renderApp("/admin/audit-log");
    const link = await screen.findByRole("link", { name: "Leyla Admin suspended the garage" });
    expect(link).toHaveAttribute("href", "/admin/garages/g-1");
    expect(screen.getByText("“Fake licence”")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "user" } });
    await waitFor(() => expect(queriesTo(fetchMock, "GET", "/admin/audit-log").at(-1)?.get("entity_type")).toBe("user"));
  });

  it("words command-line entries and decisions", () => {
    expect(
      describeAuditEntry({ ...ENTRY, actor_id: null, actor_name: null, action: "garage.created", details: { name: "Usta" } }),
    ).toEqual({ summary: "The command-line tool created the garage “Usta”", note: null, to: "/admin/garages/g-1" });
    expect(
      describeAuditEntry({
        ...ENTRY,
        action: "dispute.resolved",
        entity_type: "dispute",
        details: { resolution: "BACK_TO_REPAIR", note: "Recheck" },
      }),
    ).toEqual({ summary: "Leyla Admin resolved a dispute (back to repair)", note: "Recheck", to: "/admin/disputes" });
    expect(describeAuditEntry({ ...ENTRY, action: "something.new", entity_type: "user" }).summary).toBe(
      "Leyla Admin something.new",
    );
  });
});
