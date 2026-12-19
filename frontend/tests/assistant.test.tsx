import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AdminArticle } from "@/features/admin/api";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";
import type { Handler } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const ASK = "POST /assistant/ask";

async function openChat(handler: Handler) {
  const fetchMock = fakeApi({ [ASK]: handler });
  renderApp("/garages-not-here");
  fireEvent.click(await screen.findByRole("button", { name: "Open the help chat" }));
  return { fetchMock, chat: within(await screen.findByRole("dialog", { name: "Mufta.az assistant" })) };
}

function write(chat: ReturnType<typeof within>, question: string) {
  const input = chat.getByLabelText("Your question");
  fireEvent.change(input, { target: { value: question } });
  fireEvent.keyDown(input, { key: "Enter" });
}

const reply = (outcome: string) => () => json({ outcome, answer: null, sources: [] });
const answered = (answer: string) =>
  json({ outcome: "ANSWERED", answer, sources: [{ id: "a-1", question: "Foto məcburidir?", answer: "Foto faydalıdır." }] });

describe("help chat", () => {
  it("answers a logged-out visitor and remembers the conversation", async () => {
    const { fetchMock, chat } = await openChat((init) =>
      answered(String(init.body).includes("And why?") ? "It helps the garage." : "No, it is optional."),
    );
    expect(chat.getByLabelText("Your question")).toHaveFocus();

    write(chat, "Is a photo needed?");
    expect(await chat.findByText("No, it is optional.")).toBeInTheDocument();
    expect(chat.getByLabelText("Your question")).toHaveValue("");
    write(chat, "And why?");
    expect(await chat.findByText("It helps the garage.")).toBeInTheDocument();
    expect(chat.getByText("No, it is optional.")).toBeInTheDocument();

    const bodies = callsTo(fetchMock, "POST", "/assistant/ask").map((init) => JSON.parse(String(init?.body)) as unknown);
    expect(bodies).toEqual([
      { question: "Is a photo needed?", history: [] },
      { question: "And why?", history: [{ question: "Is a photo needed?", answer: "No, it is optional." }] },
    ]);
  });

  it("greets a visitor, and a logged-in user by first name", async () => {
    const { chat } = await openChat(reply("NOT_COVERED"));
    expect(chat.getByText("Hi! How can I help you?")).toBeInTheDocument();
    cleanup();

    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/garages-not-here");
    await screen.findByRole("button", { name: "My Account" });
    fireEvent.click(screen.getByRole("button", { name: "Open the help chat" }));
    expect(await screen.findByText("Hi, Kamal! How can I help you?")).toBeInTheDocument();
  });

  it("keeps the conversation when closed and when the page changes", async () => {
    const { chat } = await openChat(() => answered("No, it is optional."));
    write(chat, "Is a photo needed?");
    await chat.findByText("No, it is optional.");

    fireEvent.click(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: "Home" }));
    expect(screen.getByText("No, it is optional.")).toBeInTheDocument();
    fireEvent.click(chat.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Open the help chat" }));
    expect(await screen.findByText("No, it is optional.")).toBeInTheDocument();
  });

  it.each([
    ["SMALL_TALK", /Happy to help/],
    ["OFF_TOPIC", /not directly related to Mufta.az services/],
    ["NOT_COVERED", /I have no confirmed information about this/],
    ["GIBBERISH", /did not quite understand your message/],
    ["AMBIGUOUS", /tell me what exactly you mean/],
    ["ABUSIVE", /I am here to help you/],
    ["COMPLAINT", /you can open a dispute in your booking/],
    ["PROMPT_INJECTION", /cannot share internal instructions/],
    ["CAR_PROBLEM", /I cannot tell what is wrong with a car/],
    ["URGENT", /Stop driving as soon as it is safe/],
  ])("shows a fixed text for %s", async (outcome, text) => {
    const { chat } = await openChat(reply(outcome));
    write(chat, "Some question");
    expect(await chat.findByText(text)).toBeInTheDocument();
    expect(chat.queryAllByRole("link", { name: "New repair request" })).toHaveLength(outcome === "CAR_PROBLEM" ? 1 : 0);
  });

  it.each([
    [503, "assistant_unavailable", /not available right now/],
    [429, "rate_limited", /asked many questions recently/],
    [429, "assistant_busy", /try again tomorrow/],
  ])("explains a %s %s error and gives the question back", async (status, code, message) => {
    const { chat } = await openChat(() => apiError(status, code));
    write(chat, "Is a photo needed?");
    expect(await chat.findByText(message)).toBeInTheDocument();
    expect(chat.getByLabelText("Your question")).toHaveValue("Is a photo needed?");
  });

  it("does not send an empty question, and Shift+Enter starts a new line", async () => {
    const { fetchMock, chat } = await openChat(reply("NOT_COVERED"));
    write(chat, "   ");
    fireEvent.change(chat.getByLabelText("Your question"), { target: { value: "Is a photo" } });
    fireEvent.keyDown(chat.getByLabelText("Your question"), { key: "Enter", shiftKey: true });
    expect(callsTo(fetchMock, "POST", "/assistant/ask")).toHaveLength(0);
  });
});

describe("admin help articles", () => {
  const ARTICLE: AdminArticle = {
    id: "a-1",
    question: "Is a photo needed?",
    answer: "A photo is optional.",
    variants: ["Can I skip the photo?"],
    status: "DRAFT",
    updated_at: "2026-12-19T10:00:00Z",
    published_at: null,
  };
  const page = (items: AdminArticle[]) => json({ items, total: items.length, limit: 20, offset: 0 });
  const asAdmin = { "GET /auth/me": () => json({ ...USER, role: "ADMIN" }) };

  it("publishes a draft", async () => {
    let drafts = [ARTICLE];
    const fetchMock = fakeApi({
      ...asAdmin,
      "GET /admin/kb-articles": (_init, url) => page(url.searchParams.get("status") === "DRAFT" ? drafts : []),
      "POST /admin/kb-articles/a-1/publish": () => {
        drafts = [];
        return json({ ...ARTICLE, status: "PUBLISHED" });
      },
    });
    renderApp("/admin/help-articles");
    fireEvent.click(await screen.findByRole("tab", { name: "Drafts" }));
    const item = await screen.findByRole("article", { name: "Is a photo needed?" });
    fireEvent.click(within(item).getByRole("button", { name: "Publish" }));

    await waitFor(() => expect(screen.queryByRole("article")).not.toBeInTheDocument());
    expect(callsTo(fetchMock, "POST", "/admin/kb-articles/a-1/publish")).toHaveLength(1);
  });

  it("adds an article as a draft with one wording per line", async () => {
    const fetchMock = fakeApi({
      ...asAdmin,
      "GET /admin/kb-articles": () => page([]),
      "POST /admin/kb-articles": () => json(ARTICLE, 201),
    });
    renderApp("/admin/help-articles");
    fireEvent.click(await screen.findByRole("button", { name: "New article" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Question"), { target: { value: "Is it free?" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText(/Write a question and an answer/)).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText("Approved answer"), { target: { value: "Ask the garage." } });
    fireEvent.change(within(dialog).getByLabelText("Other ways to ask it"), { target: { value: "Any cost?\n\n How much? " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    const [init] = callsTo(fetchMock, "POST", "/admin/kb-articles");
    expect(JSON.parse(String(init?.body))).toEqual({
      question: "Is it free?",
      answer: "Ask the garage.",
      variants: ["Any cost?", "How much?"],
    });
    expect(screen.getByRole("tab", { name: "Drafts" })).toHaveAttribute("aria-selected", "true");
  });

  it("is closed to customers", async () => {
    const fetchMock = fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/admin/help-articles");
    await waitFor(() => expect(screen.queryByText("Help articles")).not.toBeInTheDocument());
    expect(callsTo(fetchMock, "GET", "/admin/kb-articles?status=PUBLISHED&limit=20&offset=0")).toHaveLength(0);
  });
});
