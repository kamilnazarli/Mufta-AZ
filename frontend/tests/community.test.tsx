import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CommunityReport, Post, PostDetail } from "@/features/community/api";

import { apiError, callsTo, fakeApi, json, queriesTo, renderApp, USER } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 20, offset: 0 });
const BRAKES = { id: "c-1", code: "BRAKES", name_en: "Brakes", name_az: "Əyləc" };
const me = (role: typeof USER.role = "CUSTOMER") => ({
  "GET /auth/me": () => json({ ...USER, role }),
  "GET /notifications/unread-count": () => json({ unread: 0 }),
});

const POST: Post = {
  id: "p-1",
  title: "Squeal after rain",
  excerpt: "My brakes squeal for the first few stops after it rains.",
  category: BRAKES,
  car_make: "Toyota",
  car_model: "Corolla",
  car_year: 2015,
  author_name: "Aysel M.",
  author_role: "CUSTOMER",
  created_at: "2026-12-14T09:00:00Z",
  like_count: 2,
  comment_count: 1,
  liked_by_me: false,
  is_mine: false,
};

const DETAIL: PostDetail = {
  ...POST,
  body: "My brakes squeal for the first few stops after it rains. Normal?",
  comments: [
    { id: "cm-1", author_name: "Usta R.", author_role: "GARAGE_STAFF", body: "Light rust. Normal.", created_at: "2026-12-14T10:00:00Z", is_mine: false },
  ],
};

describe("community list", () => {
  it("shows posts to visitors and asks them to log in to post", async () => {
    fakeApi({
      "GET /service-categories": () => json([BRAKES]),
      "GET /community/posts": () => json(page([POST])),
    });
    renderApp("/community");
    expect(await screen.findByRole("heading", { level: 2, name: "Squeal after rain" })).toBeInTheDocument();
    expect(screen.getByText(/Toyota Corolla 2015/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log in to post" })).toBeInTheDocument();
  });

  it("filters by topic and search text", async () => {
    const fetchMock = fakeApi({
      ...me(),
      "GET /service-categories": () => json([BRAKES]),
      "GET /community/posts": () => json(page([])),
    });
    renderApp("/community");
    fireEvent.change(await screen.findByLabelText("Topic"), { target: { value: "c-1" } });
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: " rust " } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.map(([url]) => String(url))).toContain("/api/v1/community/posts?limit=20&offset=0&category_id=c-1&q=rust"),
    );
  });

  it("checks a new post, then sends it trimmed and opens it", async () => {
    const fetchMock = fakeApi({
      ...me(),
      "GET /service-categories": () => json([BRAKES]),
      "GET /community/posts": () => json(page([])),
      "POST /community/posts": () => json(DETAIL, 201),
      "GET /community/posts/p-1": () => json(DETAIL),
    });
    renderApp("/community");
    fireEvent.click(await screen.findByRole("button", { name: "Ask a question" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Post" }));
    expect(within(dialog).getByText("Choose a topic.")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Topic"), { target: { value: "c-1" } });
    fireEvent.change(within(dialog).getByLabelText("Title"), { target: { value: " Squeal after rain " } });
    fireEvent.change(within(dialog).getByLabelText("Your question or advice"), { target: { value: "Squeals after rain. Normal?" } });
    fireEvent.change(within(dialog).getByLabelText("Year (optional)"), { target: { value: "2015" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Post" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Squeal after rain" })).toBeInTheDocument();
    const [init] = callsTo(fetchMock, "POST", "/community/posts");
    expect(JSON.parse(String(init?.body))).toEqual({
      category_id: "c-1",
      title: "Squeal after rain",
      body: "Squeals after rain. Normal?",
      car_make: null,
      car_model: null,
      car_year: 2015,
    });
  });

  it("does not let admins post", async () => {
    fakeApi({ ...me("ADMIN"), "GET /service-categories": () => json([BRAKES]), "GET /community/posts": () => json(page([])) });
    renderApp("/community");
    await screen.findByText(/No posts here yet/);
    expect(screen.queryByRole("button", { name: "Ask a question" })).not.toBeInTheDocument();
  });
});

describe("community post", () => {
  it("likes, comments, and labels garage answers", async () => {
    const fetchMock = fakeApi({
      ...me(),
      "GET /community/posts/p-1": () => json(DETAIL),
      "PUT /community/posts/p-1/like": () => json({ ...POST, like_count: 3, liked_by_me: true }),
      "POST /community/posts/p-1/comments": () =>
        json({ ...DETAIL, comments: [...DETAIL.comments, { ...DETAIL.comments[0], id: "cm-2", body: "Thanks!", is_mine: true }] }, 201),
    });
    renderApp("/community/p-1");

    const answer = await screen.findByRole("article", { name: "Comment by Usta R." });
    expect(within(answer).getByText("Garage")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Like · 2" }));
    expect(await screen.findByRole("button", { name: "Liked · 3" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.change(screen.getByLabelText("Your comment"), { target: { value: "Thanks!" } });
    fireEvent.click(screen.getByRole("button", { name: "Comment" }));
    expect(await screen.findByText("Thanks!")).toBeInTheDocument();
    expect(JSON.parse(String(callsTo(fetchMock, "POST", "/community/posts/p-1/comments")[0]?.body))).toEqual({ body: "Thanks!" });
  });

  it("reports a comment with a reason", async () => {
    const fetchMock = fakeApi({
      ...me(),
      "GET /community/posts/p-1": () => json(DETAIL),
      "POST /community/comments/cm-1/report": () => json({ created: true }, 201),
    });
    renderApp("/community/p-1");
    const comment = await screen.findByRole("article", { name: "Comment by Usta R." });
    fireEvent.click(within(comment).getByRole("button", { name: "Report" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("What is wrong with it?"), { target: { value: "Advertising" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Send report" }));
    await waitFor(() => expect(callsTo(fetchMock, "POST", "/community/comments/cm-1/report")).toHaveLength(1));
    expect(await screen.findByText(/An admin will review it/)).toBeInTheDocument();
  });
});

describe("deleting your own content", () => {
  it("deletes your post after confirming and goes back to the community", async () => {
    const fetchMock = fakeApi({
      ...me(),
      "GET /community/posts/p-1": () => json({ ...DETAIL, is_mine: true }),
      "DELETE /community/posts/p-1": () => new Response(null, { status: 204 }),
      "GET /service-categories": () => json([BRAKES]),
      "GET /community/posts": () => json(page([])),
    });
    renderApp("/community/p-1");
    expect(screen.queryByRole("button", { name: "Report" })).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "Delete post" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(callsTo(fetchMock, "DELETE", "/community/posts/p-1")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Delete post" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Post deleted")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1, name: "Community" })).toBeInTheDocument();
    expect(callsTo(fetchMock, "DELETE", "/community/posts/p-1")).toHaveLength(1);
  });

  it("deletes your own comment and offers delete only on yours", async () => {
    const mine = { ...DETAIL.comments[0]!, id: "cm-2", author_name: "Kamal A.", author_role: "CUSTOMER" as const, body: "Same here.", is_mine: true };
    const fetchMock = fakeApi({
      ...me(),
      "GET /community/posts/p-1": () => json({ ...DETAIL, comment_count: 2, comments: [...DETAIL.comments, mine] }),
      "DELETE /community/comments/cm-2": () => new Response(null, { status: 204 }),
    });
    renderApp("/community/p-1");
    const theirs = await screen.findByRole("article", { name: "Comment by Usta R." });
    expect(within(theirs).queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    const own = screen.getByRole("article", { name: "Comment by Kamal A." });
    fireEvent.click(within(own).getByRole("button", { name: "Delete" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByText("Same here.")).not.toBeInTheDocument());
    expect(screen.getByRole("heading", { name: "Comments (1)" })).toBeInTheDocument();
    expect(callsTo(fetchMock, "DELETE", "/community/comments/cm-2")).toHaveLength(1);
  });

  it("explains a refused delete", async () => {
    fakeApi({
      ...me(),
      "GET /community/posts/p-1": () => json({ ...DETAIL, is_mine: true }),
      "DELETE /community/posts/p-1": () => apiError(403, "not_author"),
    });
    renderApp("/community/p-1");
    fireEvent.click(await screen.findByRole("button", { name: "Delete post" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Only the author can delete this.")).toBeInTheDocument();
  });
});

describe("comment pages", () => {
  it("loads comments beyond the first page", async () => {
    const more = { ...DETAIL.comments[0]!, id: "cm-2", body: "Check the pads too." };
    const fetchMock = fakeApi({
      "GET /community/posts/p-1": () => json({ ...DETAIL, comment_count: 2 }),
      "GET /community/posts/p-1/comments": () => json(page([more])),
    });
    renderApp("/community/p-1");
    expect(await screen.findByRole("heading", { name: "Comments (2)" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show more comments (1)" }));
    expect(await screen.findByText("Check the pads too.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Show more comments/ })).not.toBeInTheDocument();
    expect(queriesTo(fetchMock, "GET", "/community/posts/p-1/comments")[0]?.get("offset")).toBe("1");
  });
});

describe("admin community reports", () => {
  it("hides reported content with a note", async () => {
    const report: CommunityReport = {
      id: "rp-1",
      reason: "Advertising",
      reporter_name: "Kamal A.",
      status: "OPEN",
      created_at: "2026-12-15T09:00:00Z",
      resolution: null,
      resolved_at: null,
      content: { kind: "COMMENT", post_id: "p-1", comment_id: "cm-1", title: "Squeal after rain", text: "Buy from my cousin!", author_name: "Usta R.", hidden: false, deleted_by_author: false },
    };
    let decided = false;
    const fetchMock = fakeApi({
      ...me("ADMIN"),
      "GET /admin/community-reports": () => json(page(decided ? [] : [report])),
      "POST /admin/community-reports/rp-1/resolve": () => {
        decided = true;
        return json({ ...report, status: "RESOLVED", resolution: "HIDE" });
      },
    });
    renderApp("/admin/reports");
    const item = await screen.findByRole("article", { name: "Report about a comment by Usta R." });
    fireEvent.click(within(item).getByRole("button", { name: "Hide comment" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Note for the record"), { target: { value: "Ads" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Hide" }));
    expect(await screen.findByText("No open reports.")).toBeInTheDocument();
    expect(JSON.parse(String(callsTo(fetchMock, "POST", "/admin/community-reports/rp-1/resolve")[0]?.body))).toEqual({
      action: "HIDE",
      note: "Ads",
    });
  });

  it("deletes a report after asking", async () => {
    const report: CommunityReport = {
      id: "rp-9",
      reason: "Spam",
      reporter_name: "Kamal A.",
      status: "OPEN",
      created_at: "2026-12-15T09:00:00Z",
      resolution: null,
      resolved_at: null,
      content: { kind: "POST", post_id: "p-9", comment_id: null, title: "Oil question", text: "Which oil?", author_name: "Nigar H.", hidden: false, deleted_by_author: false },
    };
    let deleted = false;
    const fetchMock = fakeApi({
      ...me("ADMIN"),
      "GET /admin/community-reports": () => json(page(deleted ? [] : [report])),
      "DELETE /admin/community-reports/rp-9": () => {
        deleted = true;
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/admin/reports");
    const item = await screen.findByRole("article", { name: "Report about a post by Nigar H." });
    fireEvent.click(within(item.closest("li") as HTMLElement).getByRole("button", { name: "Delete report" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete this report?" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("No open reports.")).toBeInTheDocument();
    expect(callsTo(fetchMock, "DELETE", "/admin/community-reports/rp-9")).toHaveLength(1);
  });

  it("shows hidden content again from the decided list", async () => {
    const hiddenReport: CommunityReport = {
      id: "rp-2",
      reason: "Spam",
      reporter_name: "Kamal A.",
      status: "RESOLVED",
      created_at: "2026-12-15T09:00:00Z",
      resolution: "HIDE",
      resolved_at: "2026-12-15T10:00:00Z",
      content: { kind: "POST", post_id: "p-2", comment_id: null, title: "Oil question", text: "Which oil?", author_name: "Nigar H.", hidden: true, deleted_by_author: false },
    };
    let shown = false;
    const fetchMock = fakeApi({
      ...me("ADMIN"),
      "GET /admin/community-reports": () =>
        json(page([{ ...hiddenReport, content: { ...hiddenReport.content, hidden: !shown } }])),
      "POST /admin/community-reports/rp-2/unhide": () => {
        shown = true;
        return json({ ...hiddenReport, content: { ...hiddenReport.content, hidden: false } });
      },
    });
    renderApp("/admin/reports");
    fireEvent.click(await screen.findByRole("tab", { name: "Decided" }));
    const item = await screen.findByRole("article", { name: "Report about a post by Nigar H." });
    fireEvent.click(within(item).getByRole("button", { name: "Show again" }));
    expect(await screen.findByText(/Hidden, then shown again/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show again" })).not.toBeInTheDocument();
    expect(callsTo(fetchMock, "POST", "/admin/community-reports/rp-2/unhide")).toHaveLength(1);
  });

  it("labels content the author deleted", async () => {
    const report: CommunityReport = {
      id: "rp-3",
      reason: "Rude",
      reporter_name: "Kamal A.",
      status: "OPEN",
      created_at: "2026-12-15T09:00:00Z",
      resolution: null,
      resolved_at: null,
      content: { kind: "POST", post_id: "p-3", comment_id: null, title: "Gone", text: "Old text", author_name: "Nigar H.", hidden: false, deleted_by_author: true },
    };
    fakeApi({ ...me("ADMIN"), "GET /admin/community-reports": () => json(page([report])) });
    renderApp("/admin/reports");
    const item = await screen.findByRole("article", { name: "Report about a post by Nigar H." });
    expect(within(item).getByText(/Deleted by the author/)).toBeInTheDocument();
  });
});
