/**
 * The single API client. It maps the backend error envelope
 * ({ error: { code, message, details, request_id } }) to a typed ApiError,
 * so the UI switches on `code`, never on message text.
 *
 * Auth uses the server's HttpOnly session cookie, sent automatically
 * (`credentials: "same-origin"`). State-changing requests also send the
 * CSRF token from the readable `mufta_csrf` cookie in `X-CSRF-Token`.
 * Nothing auth-related is ever kept in localStorage or sessionStorage.
 */

const API_BASE = "/api/v1";
const CSRF_COOKIE = "mufta_csrf";
const CSRF_HEADER = "X-CSRF-Token";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  /** Extra facts about the error, e.g. which contact details a chat message held. */
  readonly details: unknown[];

  constructor(status: number, code: string, message: string, requestId: string | null, details: unknown[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

type ErrorEnvelope = {
  error: { code: string; message: string; details: unknown[]; request_id: string | null };
};

function isErrorEnvelope(body: unknown): body is ErrorEnvelope {
  if (typeof body !== "object" || body === null || !("error" in body)) return false;
  const error = (body as { error: unknown }).error;
  return typeof error === "object" && error !== null && "code" in error && "message" in error;
}

async function toApiError(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  if (isErrorEnvelope(body)) {
    const details = Array.isArray(body.error.details) ? body.error.details : [];
    return new ApiError(response.status, body.error.code, body.error.message, body.error.request_id, details);
  }
  return new ApiError(response.status, "unknown_error", "Request failed.", null);
}

/** Value of a cookie readable by scripts, or null. */
export function readCookie(name: string): string | null {
  for (const part of document.cookie.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return decodeURIComponent(rest.join("="));
  }
  return null;
}

async function request<T>(method: string, path: string, body?: unknown, init?: RequestInit): Promise<T> {
  const isForm = body instanceof FormData;
  const headers: Record<string, string> = { Accept: "application/json" };
  // A FormData body sets its own multipart Content-Type (with the boundary).
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) headers[CSRF_HEADER] = csrf;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    method,
    credentials: "same-origin",
    headers: { ...headers, ...init?.headers },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  // Types are trusted for now; generate them from the OpenAPI schema later.
  return (await response.json()) as T;
}

export function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  return request<T>("GET", path, undefined, init);
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>("POST", path, body);
}

/** POST one file as multipart/form-data in the `file` field. */
export function apiUpload<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  return request<T>("POST", path, form);
}

export function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return request<T>("PATCH", path, body);
}

export function apiPut<T>(path: string, body?: unknown): Promise<T> {
  return request<T>("PUT", path, body);
}

export function apiDelete<T>(path: string): Promise<T> {
  return request<T>("DELETE", path);
}
