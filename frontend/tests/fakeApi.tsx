import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import { AppRoutes } from "@/app/App";
import type { User } from "@/features/accounts/api";
import { AuthProvider } from "@/features/accounts/AuthProvider";
import { LocationProvider } from "@/shared/map/LocationProvider";
import { ToastProvider } from "@/shared/ui/toaster";

export const USER: User = {
  id: "8b6f2d4e-0000-4000-8000-000000000001",
  email: "kamal@example.az",
  full_name: "Kamal Aliyev",
  phone: null,
  role: "CUSTOMER",
  preferred_language: "en",
  created_at: "2026-12-10T08:00:00Z",
  email_verified: true,
};

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

export function apiError(status: number, code: string): Response {
  return json({ error: { code, message: code, details: [], request_id: "req-1" } }, status);
}

export type Handler = (init: RequestInit, url: URL) => Response;

/**
 * Stub fetch with handlers keyed by "METHOD /path" (path after /api/v1).
 * A key may include the query string for an exact match; otherwise the path
 * alone matches and the handler gets the full URL to inspect the query.
 * Defaults: the API is healthy and nobody is logged in.
 */
export function fakeApi(handlers: Record<string, Handler> = {}) {
  const all: Record<string, Handler> = {
    "GET /health": () => json({ status: "ok" }),
    "GET /auth/me": () => apiError(401, "not_authenticated"),
    ...handlers,
  };
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const path = String(input).replace(/^\/api\/v1/, "");
    const method = init.method ?? "GET";
    const handler = all[`${method} ${path}`] ?? all[`${method} ${path.split("?")[0]}`];
    if (!handler) throw new Error(`Unexpected request: ${method} ${path}`);
    return handler(init, new URL(path, "http://api.test"));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** Calls made to one endpoint, as [init] lists. */
export function callsTo(fetchMock: ReturnType<typeof fakeApi>, method: string, path: string) {
  return fetchMock.mock.calls
    .filter(([input, init]) => String(input) === `/api/v1${path}` && (init?.method ?? "GET") === method)
    .map(([, init]) => init ?? {});
}

/** Query parameters of each call to `path` (ignoring the query), in order. */
export function queriesTo(fetchMock: ReturnType<typeof fakeApi>, method: string, path: string) {
  return fetchMock.mock.calls
    .filter(
      ([input, init]) =>
        String(input).split("?")[0] === `/api/v1${path}` && (init?.method ?? "GET") === method,
    )
    .map(([input]) => new URL(String(input), "http://api.test").searchParams);
}

export function renderApp(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <ToastProvider>
          <LocationProvider>
            <AppRoutes />
          </LocationProvider>
        </ToastProvider>
      </AuthProvider>
    </MemoryRouter>,
  );
}
