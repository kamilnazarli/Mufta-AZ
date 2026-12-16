import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AdminCategory } from "@/features/admin/api";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const asAdmin = { "GET /auth/me": () => json({ ...USER, role: "ADMIN" }) };

const BRAKES: AdminCategory = {
  id: "c-1",
  code: "BRAKES",
  name_en: "Brakes",
  name_az: "Əyləc",
  position: 2,
  is_active: true,
  garage_count: 4,
  open_request_count: 0,
};
const TYRES: AdminCategory = { ...BRAKES, id: "c-2", code: "TYRES", name_en: "Tyres", name_az: "Təkər", position: 6, garage_count: 1, open_request_count: 2 };

function body(fetchMock: ReturnType<typeof fakeApi>, method: string, path: string): unknown {
  const [init] = callsTo(fetchMock, method, path);
  return JSON.parse(String(init?.body));
}

describe("admin service categories", () => {
  it("lists categories with their use and links the page from the admin menu", async () => {
    fakeApi({ ...asAdmin, "GET /admin/service-categories": () => json([BRAKES, TYRES]) });
    renderApp("/admin/categories");

    const brakes = await screen.findByRole("article", { name: "Brakes" });
    expect(within(brakes).getByText("Offered by 4 garages · 0 open requests")).toBeInTheDocument();
    const tyres = screen.getByRole("article", { name: "Tyres" });
    // Open requests block hiding, and the page says why.
    expect(within(tyres).getByRole("button", { name: "Hide" })).toBeDisabled();
    expect(within(tyres).getByText(/can be hidden once its open requests/)).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Admin" });
    expect(within(nav).getByRole("link", { name: "Categories" })).toHaveAttribute("aria-current", "page");
  });

  it("adds a category with an upper-cased code", async () => {
    let list = [BRAKES];
    const fetchMock = fakeApi({
      ...asAdmin,
      "GET /admin/service-categories": () => json(list),
      "POST /admin/service-categories": () => {
        const glass = { ...BRAKES, id: "c-9", code: "GLASS", name_en: "Glass", name_az: "Şüşə", garage_count: 0 };
        list = [...list, glass];
        return json(glass, 201);
      },
    });
    renderApp("/admin/categories");

    fireEvent.change(await screen.findByLabelText("Code"), { target: { value: " glass " } });
    fireEvent.change(screen.getByLabelText("English name"), { target: { value: "Glass" } });
    fireEvent.change(screen.getByLabelText("Azerbaijani name"), { target: { value: "Şüşə" } });
    fireEvent.click(screen.getByRole("button", { name: "Add category" }));

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/service-categories")).toHaveLength(1));
    expect(body(fetchMock, "POST", "/admin/service-categories")).toEqual({ code: "GLASS", name_en: "Glass", name_az: "Şüşə" });
    expect(await screen.findByRole("article", { name: "Glass" })).toBeInTheDocument();
    expect(screen.getByLabelText("Code")).toHaveValue("");
  });

  it("checks the code and names before sending", async () => {
    const fetchMock = fakeApi({ ...asAdmin, "GET /admin/service-categories": () => json([BRAKES]) });
    renderApp("/admin/categories");
    fireEvent.change(await screen.findByLabelText("Code"), { target: { value: "glass-1" } });
    expect(screen.getByText("Use capital letters and _ only, starting with a letter.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Add category" }));
    expect(await screen.findByText("Fix the code first.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Code"), { target: { value: "glass" } });
    fireEvent.click(screen.getByRole("button", { name: "Add category" }));
    expect(await screen.findByText("Fill in the code and both names.")).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST", "/admin/service-categories")).toHaveLength(0);
  });

  it("explains a taken code", async () => {
    fakeApi({
      ...asAdmin,
      "GET /admin/service-categories": () => json([BRAKES]),
      "POST /admin/service-categories": () => apiError(409, "category_code_taken"),
    });
    renderApp("/admin/categories");
    fireEvent.change(await screen.findByLabelText("Code"), { target: { value: "BRAKES" } });
    fireEvent.change(screen.getByLabelText("English name"), { target: { value: "Brakes" } });
    fireEvent.change(screen.getByLabelText("Azerbaijani name"), { target: { value: "Əyləc" } });
    fireEvent.click(screen.getByRole("button", { name: "Add category" }));
    expect(await screen.findByText("Another category already uses this code.")).toBeInTheDocument();
  });

  it("renames and moves a category", async () => {
    let current = BRAKES;
    const fetchMock = fakeApi({
      ...asAdmin,
      "GET /admin/service-categories": () => json([current]),
      "PATCH /admin/service-categories/c-1": () => json((current = { ...current, name_en: "Brakes & ABS", position: 0 })),
    });
    renderApp("/admin/categories");

    fireEvent.click(within(await screen.findByRole("article", { name: "Brakes" })).getByRole("button", { name: "Edit" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Position"), { target: { value: "1.5" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("The position must be a whole number from 0 to 1000.")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("English name"), { target: { value: " Brakes & ABS " } });
    fireEvent.change(within(dialog).getByLabelText("Position"), { target: { value: "0" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(callsTo(fetchMock, "PATCH", "/admin/service-categories/c-1")).toHaveLength(1));
    expect(body(fetchMock, "PATCH", "/admin/service-categories/c-1")).toEqual({ name_en: "Brakes & ABS", name_az: "Əyləc", position: 0 });
    expect(await screen.findByRole("article", { name: "Brakes & ABS" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("hides a category and shows it again", async () => {
    let current = BRAKES;
    const fetchMock = fakeApi({
      ...asAdmin,
      "GET /admin/service-categories": () => json([current]),
      "POST /admin/service-categories/c-1/hide": () => json((current = { ...current, is_active: false })),
      "POST /admin/service-categories/c-1/show": () => json((current = { ...current, is_active: true })),
    });
    renderApp("/admin/categories");

    const item = await screen.findByRole("article", { name: "Brakes" });
    fireEvent.click(within(item).getByRole("button", { name: "Hide" }));
    expect(await within(item).findByText("Hidden")).toBeInTheDocument();
    fireEvent.click(within(item).getByRole("button", { name: "Show" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/service-categories/c-1/show")).toHaveLength(1));
    await waitFor(() => expect(within(item).queryByText("Hidden")).not.toBeInTheDocument());
  });

  it("shows why hiding was refused", async () => {
    fakeApi({
      ...asAdmin,
      "GET /admin/service-categories": () => json([BRAKES]),
      "POST /admin/service-categories/c-1/hide": () => apiError(409, "category_has_open_requests"),
    });
    renderApp("/admin/categories");
    fireEvent.click(within(await screen.findByRole("article", { name: "Brakes" })).getByRole("button", { name: "Hide" }));
    expect(await screen.findByText(/Customers have open requests in this category/)).toBeInTheDocument();
  });

  it("shows a load error with a retry", async () => {
    fakeApi({ ...asAdmin, "GET /admin/service-categories": () => apiError(500, "internal_error") });
    renderApp("/admin/categories");
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("sends other roles away", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/admin/categories");
    await waitFor(() =>
      expect(screen.queryByRole("heading", { level: 1, name: "Service categories" })).not.toBeInTheDocument(),
    );
  });
});
