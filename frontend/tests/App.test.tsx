import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { apiError, fakeApi, json, renderApp, USER } from "./fakeApi";

describe("Landing page", () => {
  it("shows the main headline, and links its sections from the footer", () => {
    fakeApi();
    renderApp();

    expect(
      screen.getByRole("heading", { level: 1, name: /compare itemized repair quotes/i }),
    ).toBeInTheDocument();
    const about = screen.getByRole("navigation", { name: "About Mufta.az" });
    expect(within(about).getByRole("link", { name: "How it works" })).toHaveAttribute(
      "href",
      "/#how-it-works",
    );
  });

  it("lists the five repair lifecycle steps in order", () => {
    fakeApi();
    renderApp();

    const section = screen
      .getByRole("heading", { level: 2, name: /one request connects you/i })
      .closest("section");
    if (!section) throw new Error("How-it-works section not found");
    const steps = within(section)
      .getAllByRole("heading", { level: 3 })
      .map((heading) => heading.textContent);
    expect(steps).toEqual(["Requested", "Quoted", "Booked", "In Repair", "Completed"]);
  });

  it("labels the sample quote table as an example and marks the lowest total in text", () => {
    fakeApi();
    renderApp();

    const table = screen.getByRole("table", { name: /example offers/i });
    expect(screen.getByText("Illustrative example")).toBeInTheDocument();
    const lowestRow = within(table).getByRole("row", { name: /garage b/i });
    expect(within(lowestRow).getByText("Lowest")).toBeInTheDocument();
  });

  it("offers log in and sign up to visitors", async () => {
    fakeApi();
    renderApp();

    expect(await screen.findByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: "Sign up" })).toHaveAttribute("href", "/register");
  });

  it("shows the My Account menu instead when logged in", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp();

    expect(await screen.findByRole("button", { name: "My Account" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Log in" })).not.toBeInTheDocument();
  });

  it("shows the API as online when the health check succeeds", async () => {
    fakeApi();
    renderApp();

    expect(await screen.findByText("API online")).toBeInTheDocument();
  });

  it("shows the API as unavailable when the health check fails", async () => {
    fakeApi({ "GET /health": () => apiError(503, "not_ready") });
    renderApp();

    expect(await screen.findByText("API unavailable")).toBeInTheDocument();
  });
});
