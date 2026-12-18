import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Vehicle } from "@/features/repairs/api";
import { changedFields } from "@/features/repairs/vehicleChanges";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 100, offset: 0 });

const COROLLA: Vehicle = {
  id: "v-1",
  make: "Toyota",
  model: "Corolla",
  year: 2015,
  fuel_type: "PETROL",
  transmission: null,
  plate_number: "10-AB-123",
  vin: null,
  created_at: "2026-12-10T08:00:00Z",
  updated_at: "2026-12-10T08:00:00Z",
};

const asCustomer = { "GET /auth/me": () => json(USER) };

function bodyOf(fetchMock: ReturnType<typeof fakeApi>, method: string, path: string): unknown {
  const [init] = callsTo(fetchMock, method, path);
  return JSON.parse(String(init?.body));
}

describe("My cars", () => {
  it("lists the customer's cars with their details", async () => {
    fakeApi({ ...asCustomer, "GET /vehicles": () => json(page([COROLLA])) });
    renderApp("/cars");

    const card = await screen.findByRole("article", { name: "Toyota Corolla (2015)" });
    expect(within(card).getByText("Petrol")).toBeInTheDocument();
    expect(within(card).getByText("10-AB-123")).toBeInTheDocument();
  });

  it("adds a car after checking the year and VIN", async () => {
    let cars: Vehicle[] = [];
    const fetchMock = fakeApi({
      ...asCustomer,
      "GET /vehicles": () => json(page(cars)),
      "POST /vehicles": () => {
        cars = [{ ...COROLLA, id: "v-2", make: "Kia", model: "Rio", year: 2020, plate_number: null, fuel_type: null }];
        return json(cars[0], 201);
      },
    });
    renderApp("/cars");

    fireEvent.click(await screen.findByRole("button", { name: "Add your first car" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Make"), { target: { value: " Kia " } });
    fireEvent.change(within(dialog).getByLabelText("Model"), { target: { value: "Rio" } });
    fireEvent.change(within(dialog).getByLabelText("Year"), { target: { value: "1900" } });
    fireEvent.change(within(dialog).getByLabelText("VIN (optional)"), { target: { value: "ABC" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add car" }));

    expect(await within(dialog).findByText(/Enter a year between 1950/)).toBeInTheDocument();
    expect(within(dialog).getByText(/17 letters and digits/)).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST", "/vehicles")).toHaveLength(0);

    fireEvent.change(within(dialog).getByLabelText("Year"), { target: { value: "2020" } });
    fireEvent.change(within(dialog).getByLabelText("VIN (optional)"), { target: { value: "" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add car" }));

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/vehicles")).toHaveLength(1));
    expect(bodyOf(fetchMock, "POST", "/vehicles")).toEqual({
      make: "Kia",
      model: "Rio",
      year: 2020,
      fuel_type: null,
      transmission: null,
      plate_number: null,
      vin: null,
    });
    expect(await screen.findByRole("article", { name: "Kia Rio (2020)" })).toBeInTheDocument();
  });

  it("sends only the changed fields when editing, and null to clear one", async () => {
    const fetchMock = fakeApi({
      ...asCustomer,
      "GET /vehicles": () => json(page([COROLLA])),
      "PATCH /vehicles/v-1": () => json({ ...COROLLA, transmission: "AUTOMATIC", plate_number: null }),
    });
    renderApp("/cars");

    fireEvent.click(await screen.findByRole("button", { name: "Edit Toyota Corolla (2015)" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Gearbox (optional)"), { target: { value: "AUTOMATIC" } });
    fireEvent.change(within(dialog).getByLabelText("Plate number (optional)"), { target: { value: "  " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() => expect(callsTo(fetchMock, "PATCH", "/vehicles/v-1")).toHaveLength(1));
    expect(bodyOf(fetchMock, "PATCH", "/vehicles/v-1")).toEqual({ transmission: "AUTOMATIC", plate_number: null });
  });

  it("removes a car after confirming, and shows a server error", async () => {
    let fail = true;
    const fetchMock = fakeApi({
      ...asCustomer,
      "GET /vehicles": () => json(page(fail ? [COROLLA] : [])),
      "DELETE /vehicles/v-1": () => {
        if (fail) {
          fail = false;
          return apiError(429, "rate_limited");
        }
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/cars");

    fireEvent.click(await screen.findByRole("button", { name: "Remove Toyota Corolla (2015)" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/keep showing it/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove car" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(/try again later/i);

    fireEvent.click(within(dialog).getByRole("button", { name: "Remove car" }));
    await waitFor(() => expect(callsTo(fetchMock, "DELETE", "/vehicles/v-1")).toHaveLength(2));
    expect(await screen.findByText(/not added a car yet/)).toBeInTheDocument();
  });

  it("is for customers only", async () => {
    fakeApi({ "GET /auth/me": () => json({ ...USER, role: "GARAGE_STAFF" }) });
    renderApp("/cars");
    await waitFor(() => expect(screen.queryByRole("heading", { name: "My cars" })).not.toBeInTheDocument());
  });

  it("diffs edits field by field", () => {
    const before = { make: "Toyota", model: "Corolla", year: 2015, plate_number: "X", vin: null };
    expect(changedFields(before, { ...before })).toEqual({});
    expect(changedFields(before, { ...before, year: 2016, plate_number: null })).toEqual({
      year: 2016,
      plate_number: null,
    });
  });
});
