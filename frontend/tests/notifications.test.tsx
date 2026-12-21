import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AppNotification } from "@/features/notifications/api";
import { describeNotification } from "@/features/notifications/describe";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 20, offset: 0 });

function note(overrides: Partial<AppNotification>): AppNotification {
  return {
    id: "n-1",
    kind: "BOOKING_STATUS",
    payload: { booking_id: "b-1", garage_id: "g-1", title: "Brakes squeal", status: "AWAITING_CONFIRMATION" },
    read: false,
    created_at: "2026-12-15T09:00:00Z",
    ...overrides,
  };
}

describe("notification bell", () => {
  it("shows the unread count to logged-in users", async () => {
    fakeApi({
      "GET /auth/me": () => json(USER),
      "GET /notifications/unread-count": () => json({ unread: 3 }),
    });
    renderApp("/garages-not-here");
    expect(await screen.findByRole("link", { name: "Notifications, 3 unread" })).toHaveAttribute("href", "/notifications");
  });

  it("is not shown to visitors", async () => {
    fakeApi();
    renderApp("/garages-not-here");
    await screen.findAllByRole("link", { name: "Log in" });
    expect(screen.queryByRole("link", { name: /^Notifications/ })).not.toBeInTheDocument();
  });
});

describe("notifications page", () => {
  it("marks a notification read and opens what it is about", async () => {
    const fetchMock = fakeApi({
      "GET /auth/me": () => json(USER),
      "GET /notifications/unread-count": () => json({ unread: 1 }),
      "GET /notifications": () => json(page([note({})])),
      "POST /notifications/n-1/read": () => new Response(null, { status: 204 }),
      // The booking page itself is covered in repairs.test.tsx; a 404 keeps this test about navigation.
      "GET /bookings/b-1": () => apiError(404, "not_found"),
    });
    renderApp("/notifications");

    fireEvent.click(await screen.findByRole("button", { name: /The garage marked “Brakes squeal” done/ }));

    await waitFor(() => expect(callsTo(fetchMock, "POST", "/notifications/n-1/read")).toHaveLength(1));
    await waitFor(() => expect(callsTo(fetchMock, "GET", "/bookings/b-1")).toHaveLength(1));
    expect(await screen.findByText("This page does not exist or is not yours.")).toBeInTheDocument();
  });

  it("marks everything read", async () => {
    let read = false;
    const fetchMock = fakeApi({
      "GET /auth/me": () => json(USER),
      "GET /notifications/unread-count": () => json({ unread: read ? 0 : 1 }),
      "GET /notifications": () => json(page([note({ read })])),
      "POST /notifications/read-all": () => {
        read = true;
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/notifications");
    fireEvent.click(await screen.findByRole("button", { name: "Mark all as read" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/notifications/read-all")).toHaveLength(1));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Mark all as read" })).not.toBeInTheDocument());
  });
});

describe("describeNotification", () => {
  it("links garage staff to their workspace and customers to their booking", () => {
    const n = note({ payload: { booking_id: "b-1", garage_id: "g-1", title: "Brakes", status: "CONFIRMED" } });
    expect(describeNotification(n, "GARAGE_STAFF")).toEqual({
      text: "Your offer was accepted: “Brakes” is booked",
      to: "/garage/g-1/bookings/b-1",
    });
    expect(describeNotification(n, "CUSTOMER").to).toBe("/bookings/b-1");
  });

  it("words every kind", () => {
    const kinds = [
      ["REQUEST_RECEIVED", { request_id: "r-1", garage_id: "g-1", title: "T" }, "/garage/g-1/requests/r-1"],
      ["OFFER_RECEIVED", { request_id: "r-1", title: "T", garage_name: "Usta" }, "/requests/r-1"],
      ["EXTRA_WORK_DECIDED", { booking_id: "b-1", garage_id: "g-1", approved: true }, "/garage/g-1/bookings/b-1"],
      ["MESSAGE_RECEIVED", { conversation_id: "c-1", sender_name: "Usta" }, "/messages/c-1"],
      ["POST_COMMENTED", { post_id: "p-1", sender_name: "Aysel", title: "T" }, "/community/p-1"],
    ] as const;
    for (const [kind, payload, to] of kinds) {
      const result = describeNotification(note({ kind, payload }), "GARAGE_STAFF");
      expect(result.to).toBe(to);
      expect(result.text).not.toBe("");
    }
  });

  it("tells admins who tried to share contact details, and where", () => {
    const n = note({ kind: "CONTACT_BLOCKED", payload: { place: "quote", kinds: ["messenger", "phone"], sender_name: "Usta" } });
    expect(describeNotification(n, "ADMIN")).toEqual({
      text: "Usta tried to share contact details (messenger, phone) in an offer. It was not sent.",
      to: "/admin/users",
    });
  });
});
