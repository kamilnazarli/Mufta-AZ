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

  it("updates the bell once the open chat is read", async () => {
    let read = false;
    fakeApi({
      ...me(),
      "GET /notifications/unread-count": () => json({ unread: read ? 0 : 1 }),
      "GET /conversations": () => json(page([CONVERSATION])),
      "GET /conversations/cv-1": () => {
        read = true;
        return json(DETAIL);
      },
    });
    renderApp("/messages/cv-1");
    await screen.findByText("Are you open on Saturday?");
    expect(await screen.findByRole("link", { name: "Notifications" })).toBeInTheDocument();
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
    // The greyed-out copy is replaced by the server's once it answers.
    await waitFor(() => expect(screen.queryByText("Sending…")).not.toBeInTheDocument());
    expect(screen.getByText("Great, see you.")).toBeInTheDocument();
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
      // The greyed-out copy is replaced by the server's once it answers.
    await waitFor(() => expect(screen.queryByText("Sending…")).not.toBeInTheDocument());
    expect(screen.getByText("Thanks!")).toBeInTheDocument();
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
  it("sends with Enter and keeps Shift+Enter for a new line", async () => {
    const fetchMock = fakeApi({
      ...me(),
      "GET /conversations": () => json(page([CONVERSATION])),
      "GET /conversations/cv-1": () => json(DETAIL),
      "POST /conversations/cv-1/messages": () =>
        json({ ...DETAIL, messages: [...DETAIL.messages, { ...DETAIL.messages[0]!, id: "m-3", body: "On my way" }] }, 201),
    });
    renderApp("/messages/cv-1");
    const box = await screen.findByLabelText("Your message");
    fireEvent.change(box, { target: { value: "On my way" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    expect(callsTo(fetchMock, "POST", "/conversations/cv-1/messages")).toHaveLength(0);
    fireEvent.keyDown(box, { key: "Enter" });
    // The greyed-out copy is replaced by the server's once it answers.
    await waitFor(() => expect(screen.queryByText("Sending…")).not.toBeInTheDocument());
    expect(screen.getByText("On my way")).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST", "/conversations/cv-1/messages")).toHaveLength(1);
    // The chat list sits beside the chat, with this chat marked as the open one and read.
    const row = await screen.findByRole("link", { name: /Usta Servis/, current: "page" });
    expect(row.textContent).not.toContain("Unread:");
  });

  it("refuses contact details, shows what was found and keeps the text", async () => {
    fakeApi({
      ...me(),
      "GET /conversations/cv-1": () => json(DETAIL),
      "POST /conversations/cv-1/messages": () =>
        json(
          {
            error: {
              code: "contact_info_not_allowed",
              message: "Contact details can't be shared.",
              details: [{ kind: "phone", text: "050 123 45 67" }],
              request_id: null,
            },
          },
          422,
        ),
    });
    renderApp("/messages/cv-1");
    const box = await screen.findByLabelText("Your message");
    fireEvent.change(box, { target: { value: "Call me 050 123 45 67" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const alert = await screen.findByText(/can't be shared in Mufta chats/);
    expect(alert).toBeInTheDocument();
    expect(screen.getByText("050 123 45 67").tagName).toBe("MARK");
    expect(box).toHaveValue("Call me 050 123 45 67");
    expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();
    expect(screen.queryByText("Call me 050 123 45 67", { selector: "p" })).not.toBeInTheDocument();
  });

  it("separates days in the chat", async () => {
    const days = {
      ...DETAIL,
      messages: [
        { ...DETAIL.messages[0]!, created_at: "2026-12-14T09:00:00Z" },
        { ...DETAIL.messages[1]!, created_at: "2026-12-15T09:05:00Z" },
      ],
    };
    fakeApi({ ...me(), "GET /conversations/cv-1": () => json(days) });
    renderApp("/messages/cv-1");
    expect(await screen.findByText("14 December 2026")).toBeInTheDocument();
    expect(screen.getByText("15 December 2026")).toBeInTheDocument();
  });
});
