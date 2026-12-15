import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AdminReview } from "@/features/admin/api";

import { callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 20, offset: 0 });
const asAdmin = { "GET /auth/me": () => json({ ...USER, role: "ADMIN" }) };

const REVIEW: AdminReview = {
  id: "rv-1",
  garage_name: "Usta Servis",
  garage_slug: "usta-servis",
  rating: 1,
  comment: "Rude staff!",
  author_name: "Kamal A.",
  is_demo: false,
  created_at: "2026-12-13T10:00:00Z",
  hidden_at: null,
  hidden_reason: null,
};

describe("admin reviews", () => {
  it("hides a review with a reason", async () => {
    let hidden = false;
    const fetchMock = fakeApi({
      ...asAdmin,
      // The "Shown" tab lists the review until it is hidden.
      "GET /admin/reviews": () => json(page(hidden ? [] : [REVIEW])),
      "POST /admin/reviews/rv-1/hide": () => {
        hidden = true;
        return json({ ...REVIEW, hidden_at: "2026-12-15T10:00:00Z", hidden_reason: "Insults staff" });
      },
    });
    renderApp("/admin/reviews");

    const item = await screen.findByRole("article", { name: "Review of Usta Servis by Kamal A." });
    fireEvent.click(within(item).getByRole("button", { name: "Hide" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "Hide review" })).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: " Insults staff " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Hide review" }));

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/admin/reviews/rv-1/hide")).toHaveLength(1));
    const [init] = callsTo(fetchMock, "POST", "/admin/reviews/rv-1/hide");
    expect(JSON.parse(String(init?.body))).toEqual({ reason: "Insults staff" });
    expect(await screen.findByText("No reviews yet.")).toBeInTheDocument();
  });

  it("links every admin page", async () => {
    fakeApi({ ...asAdmin, "GET /admin/reviews": () => json(page([])) });
    renderApp("/admin/reviews");
    const nav = await screen.findByRole("navigation", { name: "Admin" });
    expect(within(nav).getByRole("link", { name: "Disputes" })).toHaveAttribute("href", "/admin/disputes");
    expect(within(nav).getByRole("link", { name: "Reviews" })).toHaveAttribute("aria-current", "page");
  });

  it("sends other roles away", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/admin/reviews");
    await waitFor(() => expect(screen.queryByRole("heading", { level: 1, name: "Reviews" })).not.toBeInTheDocument());
  });
});
