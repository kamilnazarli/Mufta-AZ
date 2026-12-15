import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Conversation, ConversationDetail } from "@/features/messages/api";

import { callsTo, fakeApi, json, queriesTo, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 20, offset: 0 });
const me = (role: typeof USER.role = "CUSTOMER") => ({
  "GET /auth/me": () => json({ ...USER, role }),
  "GET /notifications/unread-count": () => json({ unread: 0 }),
});

const CONVERSATION: Conversation = {
  id: "cv-1",
  counterpart: { kind: "GARAGE", name: "Usta Servis", garage_slug: "usta-servis" },
  as_garage: null,
  last_message: "Yes, 9 to 18.",
  last_message_at: "2026-12-15T09:05:00Z",
  unread: true,
  blocked: false,
  blocked_by_me: false,
};

const DETAIL: ConversationDetail = {
  ...CONVERSATION,
  unread: false,
  messages: [
    { id: "m-1", body: "Are you open on Saturday?", sent_by_me: true, sender_name: "Kamal A.", created_at: "2026-12-15T09:00:00Z" },
    { id: "m-2", body: "Yes, 9 to 18.", sent_by_me: false, sender_name: "Usta Servis", created_at: "2026-12-15T09:05:00Z" },
  ],
  has_earlier: false,
};

describe("messages", () => {
  it("lists conversations with unread ones marked", async () => {
    fakeApi({ ...me(), "GET /conversations": () => json(page([CONVERSATION])) });
    renderApp("/messages");
    const link = await screen.findByRole("link", { name: /Unread:\s*Usta Servis/ });
    expect(link).toHaveAttribute("href", "/messages/cv-1");
    expect(within(link).getByText("Yes, 9 to 18.")).toBeInTheDocument();
  });

  it("sends a message and shows the server's thread", async () => {
    const fetchMock = fakeApi({
      ...me(),
      "GET /conversations/cv-1": () => json(DETAIL),
      "POST /conversations/cv-1/messages": () =>
        json({ ...DETAIL, messages: [...DETAIL.messages, { ...DETAIL.messages[0], id: "m-3", body: "Great, see you." }] }, 201),
    });
    renderApp("/messages/cv-1");
    expect(await screen.findByText("Are you open on Saturday?")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Your message"), { target: { value: "  Great, see you. " } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Great, see you.")).toBeInTheDocument();
    const [init] = callsTo(fetchMock, "POST", "/conversations/cv-1/messages");
    expect(JSON.parse(String(init?.body))).toEqual({ body: "Great, see you." });
    expect(screen.getByLabelText("Your message")).toHaveValue("");
  });

  it("keeps working when the browser's scrollIntoView returns a Promise", async () => {
    // Current Chromium does this; the thread used to crash on its next render.
    const scroll = vi.fn(() => Promise.resolve());
    Element.prototype.scrollIntoView = scroll as unknown as Element["scrollIntoView"];
    try {
      fakeApi({
        ...me(),
        "GET /conversations/cv-1": () => json(DETAIL),
        "POST /conversations/cv-1/messages": () =>
          json({ ...DETAIL, messages: [...DETAIL.messages, { ...DETAIL.messages[0]!, id: "m-3", body: "Thanks!" }] }, 201),
      });
      renderApp("/messages/cv-1");
      expect(await screen.findByText("Are you open on Saturday?")).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText("Your message"), { target: { value: "Thanks!" } });
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
      expect(await screen.findByText("Thanks!")).toBeInTheDocument();
      expect(screen.getByLabelText("Your message")).toBeInTheDocument();
      expect(scroll).toHaveBeenCalled();
    } finally {
      delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView;
    }
  });

  it("loads earlier messages above the latest ones", async () => {
    const earlier = { id: "m-0", body: "Hello, do you fix brakes?", sent_by_me: true, sender_name: "Kamal A.", created_at: "2026-12-14T09:00:00Z" };
    const fetchMock = fakeApi({
      ...me(),
      "GET /conversations/cv-1": () => json({ ...DETAIL, has_earlier: true }),
      "GET /conversations/cv-1/messages": () => json({ messages: [earlier], has_earlier: false }),
    });
    renderApp("/messages/cv-1");
    fireEvent.click(await screen.findByRole("button", { name: "Show earlier messages" }));
    expect(await screen.findByText("Hello, do you fix brakes?")).toBeInTheDocument();
    const bodies = within(screen.getByRole("list", { name: "Messages" })).getAllByRole("listitem").map((li) => li.textContent);
    expect(bodies[0]).toContain("Hello, do you fix brakes?");
    expect(bodies).toHaveLength(3);
    expect(screen.queryByRole("button", { name: "Show earlier messages" })).not.toBeInTheDocument();
    expect(queriesTo(fetchMock, "GET", "/conversations/cv-1/messages")[0]?.get("before")).toBe("m-1");
  });

  it("blocks a conversation and stops writing", async () => {
    fakeApi({
      ...me(),
      "GET /conversations/cv-1": () => json(DETAIL),
      "POST /conversations/cv-1/block": () => json({ ...CONVERSATION, blocked: true, blocked_by_me: true }),
    });
    renderApp("/messages/cv-1");
    fireEvent.click(await screen.findByRole("button", { name: "Block" }));
    expect(await screen.findByText(/You blocked this conversation/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Your message")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Unblock" })).toBeInTheDocument();
  });

  it("does not offer to unblock what the other side blocked", async () => {
    fakeApi({ ...me(), "GET /conversations/cv-1": () => json({ ...DETAIL, blocked: true, blocked_by_me: false }) });
    renderApp("/messages/cv-1");
    expect(await screen.findByText("This conversation is blocked.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /block/i })).not.toBeInTheDocument();
  });

  it("starts a conversation from a community post", async () => {
    const post = {
      id: "p-1",
      title: "Squeal after rain",
      excerpt: "",
      body: "My brakes squeal after rain.",
      category: null,
      car_make: null,
      car_model: null,
      car_year: null,
      author_name: "Aysel M.",
      author_role: "CUSTOMER",
      created_at: "2026-12-14T09:00:00Z",
      like_count: 0,
      comment_count: 0,
      liked_by_me: false,
      is_mine: false,
      comments: [],
    };
    const fetchMock = fakeApi({
      ...me(),
      "GET /community/posts/p-1": () => json(post),
      "POST /conversations": () => json({ ...CONVERSATION, id: "cv-2" }, 201),
      "GET /conversations/cv-2": () => json({ ...DETAIL, id: "cv-2", messages: [] }),
    });
    renderApp("/community/p-1");
    fireEvent.click(await screen.findByRole("button", { name: "Message Aysel M." }));
    expect(await screen.findByText("No messages yet. Say hello.")).toBeInTheDocument();
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/conversations")).toHaveLength(1));
    expect(JSON.parse(String(callsTo(fetchMock, "POST", "/conversations")[0]?.body))).toEqual({ via_post_id: "p-1" });
  });
});
