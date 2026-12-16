import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => {
  document.cookie = "mufta_csrf=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

function mainNav() {
  return screen.getByRole("navigation", { name: "Main" });
}

/** Radix menus open on pointer down (a real click), not on a synthetic click. */
function openMenu(trigger: HTMLElement) {
  fireEvent.pointerDown(trigger, { button: 0, ctrlKey: false, pointerType: "mouse" });
}

describe("Main navigation", () => {
  it.each([
    ["GARAGE_STAFF", "Garage workspace", "/garage"],
    ["ADMIN", "Admin", "/admin"],
  ] as const)("gives %s their own workspace link instead of My Requests", async (role, label, href) => {
    fakeApi({ "GET /auth/me": () => json({ ...USER, role }) });
    renderApp("/garages-not-here");

    expect(await within(mainNav()).findByRole("link", { name: label })).toHaveAttribute("href", href);
    expect(within(mainNav()).queryByRole("link", { name: "My Requests" })).not.toBeInTheDocument();
  });

  it("links the four main sections and marks the current one", () => {
    fakeApi();
    renderApp("/community");

    const links = within(mainNav()).getAllByRole("link");
    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["Home", "/"],
      ["Garages", "/garages"],
      ["Community", "/community"],
      ["My Requests", "/requests"],
    ]);
    expect(within(mainNav()).getByRole("link", { name: "Community" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(mainNav()).getByRole("link", { name: "Home" })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("is on every page, including login and not-found pages", async () => {
    fakeApi();
    renderApp("/no-such-page");

    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(mainNav()).toBeInTheDocument();
  });

  it("navigates between sections", async () => {
    fakeApi();
    renderApp("/");

    fireEvent.click(within(mainNav()).getByRole("link", { name: "Community" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Community" })).toBeInTheDocument();
  });
});

describe("My Requests", () => {
  it("My Requests asks visitors to log in first", async () => {
    fakeApi();
    renderApp("/requests");

    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  });

  it("My Requests is shown to logged-in users", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/requests");

    expect(await screen.findByRole("heading", { level: 1, name: "My Requests" })).toBeInTheDocument();
  });
});

describe("Home page garage search", () => {
  it("opens the Garages page", async () => {
    fakeApi();
    renderApp("/");

    const search = screen.getByRole("search", { name: "Find a garage" });
    fireEvent.change(within(search).getByLabelText("Garage name"), {
      target: { value: "  Nəsimi  " },
    });
    fireEvent.click(within(search).getByRole("button", { name: "Find a garage" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Garages" })).toBeInTheDocument();
  });
});

describe("My Account menu", () => {
  it("shows who is logged in and links the account pages", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/");

    openMenu(await screen.findByRole("button", { name: "My Account" }));

    const menu = await screen.findByRole("menu");
    expect(within(menu).getByText("kamal@example.az")).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Account details" })).toHaveAttribute(
      "href",
      "/account",
    );
  });

  it("logs out with the CSRF token and confirms it", async () => {
    document.cookie = "mufta_csrf=csrf-9; path=/";
    const api = fakeApi({
      "GET /auth/me": () => json(USER),
      "POST /auth/logout": () => new Response(null, { status: 204 }),
    });
    renderApp("/community");

    openMenu(await screen.findByRole("button", { name: "My Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Log out" }));

    expect(await screen.findByText("You have logged out.")).toBeInTheDocument();
    // The menu hides the rest of the page until it has closed.
    expect(await screen.findByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(callsTo(api, "POST", "/auth/logout")[0]?.headers).toMatchObject({
      "X-CSRF-Token": "csrf-9",
    });
  });

  it("reports a failed logout instead of pretending", async () => {
    fakeApi({
      "GET /auth/me": () => json(USER),
      "POST /auth/logout": () => apiError(503, "service_unavailable"),
    });
    renderApp("/");

    openMenu(await screen.findByRole("button", { name: "My Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Log out" }));

    expect(await screen.findByText("Could not log out")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "My Account" })).toBeInTheDocument();
  });
});

describe("Mobile menu", () => {
  it("opens with the main sections and account actions, and closes on navigation", async () => {
    fakeApi();
    renderApp("/");

    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));

    const dialog = await screen.findByRole("dialog");
    const nav = within(dialog).getByRole("navigation", { name: "Mobile" });
    expect(within(nav).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "Home",
      "Garages",
      "Community",
      "My Requests",
    ]);
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Home" }).className).toContain("bg-sky-50");
    expect(within(dialog).getByRole("link", { name: "Sign up" })).toHaveAttribute(
      "href",
      "/register",
    );

    fireEvent.click(within(nav).getByRole("link", { name: "Community" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Community" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("page error boundary", () => {
  it("shows a message and keeps the navigation when a page crashes", async () => {
    // An empty booking makes the booking page throw while rendering.
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    fakeApi({ "GET /auth/me": () => json(USER), "GET /bookings/b-1": () => json({}) });
    renderApp("/bookings/b-1");

    expect(await screen.findByRole("heading", { name: "This page could not be shown" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(consoleError).toHaveBeenCalled();
    consoleError.mockRestore();
  });
});
