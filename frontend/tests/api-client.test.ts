import { describe, expect, it, vi } from "vitest";

import { ApiError, apiGet } from "@/shared/api/client";

describe("apiGet", () => {
  it("maps the backend error envelope to ApiError", async () => {
    const body = {
      error: { code: "not_found", message: "Not Found", details: [], request_id: "req-1" },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 404 })),
    );

    const error = await apiGet("/missing").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: "not_found", requestId: "req-1" });
  });

  it("falls back to unknown_error when the body is not an envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("oops", { status: 502 })));

    const error = await apiGet("/broken").catch((e: unknown) => e);

    expect(error).toMatchObject({ status: 502, code: "unknown_error" });
  });
});
