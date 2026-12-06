import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { App } from "@/app/App";

function stubFetch(response: Response) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
}

function renderWithHealthyApi() {
  stubFetch(new Response(JSON.stringify({ status: "ok" }), { status: 200 }));
  render(<App />);
}

describe("Landing page", () => {
  it("shows the main headline and section navigation", () => {
    renderWithHealthyApi();

    expect(
      screen.getByRole("heading", { level: 1, name: /compare itemized repair quotes/i }),
    ).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "How it works" })).toHaveAttribute(
      "href",
      "#how-it-works",
    );
  });

  it("lists the five repair lifecycle steps in order", () => {
    renderWithHealthyApi();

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
    renderWithHealthyApi();

    const table = screen.getByRole("table", { name: /example offers/i });
    expect(screen.getByText("Illustrative example")).toBeInTheDocument();
    const lowestRow = within(table).getByRole("row", { name: /garage b/i });
    expect(within(lowestRow).getByText("Lowest")).toBeInTheDocument();
  });

  it("shows account buttons as disabled until accounts exist", () => {
    renderWithHealthyApi();

    expect(screen.getByRole("button", { name: "Log in" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Sign up" })).toBeDisabled();
  });

  it("shows the API as online when the health check succeeds", async () => {
    renderWithHealthyApi();

    expect(await screen.findByText("API online")).toBeInTheDocument();
  });

  it("shows the API as unavailable when the health check fails", async () => {
    stubFetch(new Response("", { status: 503 }));
    render(<App />);

    expect(await screen.findByText("API unavailable")).toBeInTheDocument();
  });
});
