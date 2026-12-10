import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiGet, apiPatch, apiPost } from "@/shared/api/client";

function stubFetch(response: Response) {
  const fetchMock = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function headersOf(fetchMock: ReturnType<typeof stubFetch>): Record<string, string> {
  const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
  return init.headers as Record<string, string>;
}

afterEach(() => {
  document.cookie = "mufta_csrf=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

describe("api client", () => {
  it("maps the backend error envelope to ApiError", async () => {
    const body = {
      error: { code: "not_found", message: "Not Found", details: [], request_id: "req-1" },
    };
    stubFetch(new Response(JSON.stringify(body), { status: 404 }));

    const error = await apiGet("/missing").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: "not_found", requestId: "req-1" });
  });

  it("falls back to unknown_error when the body is not an envelope", async () => {
    stubFetch(new Response("oops", { status: 502 }));

    const error = await apiGet("/broken").catch((e: unknown) => e);

    expect(error).toMatchObject({ status: 502, code: "unknown_error" });
  });

  it("sends the CSRF cookie as a header on POST and PATCH, never on GET", async () => {
    document.cookie = "mufta_csrf=token%2Fwith-chars; path=/";

    const post = stubFetch(new Response("{}", { status: 200 }));
    await apiPost("/x", { a: 1 });
    expect(headersOf(post)["X-CSRF-Token"]).toBe("token/with-chars");
    expect(headersOf(post)["Content-Type"]).toBe("application/json");
    expect(post.mock.calls[0]?.[1]).toMatchObject({ credentials: "same-origin", body: '{"a":1}' });

    const patch = stubFetch(new Response("{}", { status: 200 }));
    await apiPatch("/x", {});
    expect(headersOf(patch)["X-CSRF-Token"]).toBe("token/with-chars");

    const get = stubFetch(new Response("{}", { status: 200 }));
    await apiGet("/x");
    expect(headersOf(get)["X-CSRF-Token"]).toBeUndefined();
  });

  it("returns nothing for 204 responses", async () => {
    stubFetch(new Response(null, { status: 204 }));

    await expect(apiPost("/auth/logout")).resolves.toBeUndefined();
  });
});
