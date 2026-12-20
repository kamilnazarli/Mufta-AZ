import { fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

function type(label: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

function setCsrfCookie(value: string | null) {
  document.cookie =
    value === null
      ? "mufta_csrf=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT"
      : `mufta_csrf=${value}; path=/`;
}

beforeEach(() => setCsrfCookie(null));
afterEach(() => setCsrfCookie(null));

describe("Log in", () => {
  it("logs in and opens the home page", async () => {
    const api = fakeApi({ "POST /auth/login": () => json(USER) });
    renderApp("/login");

    type("Email", "kamal@example.az");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("heading", { level: 1, name: /compare itemized repair quotes/i })).toBeInTheDocument();
    const [login] = callsTo(api, "POST", "/auth/login");
    expect(JSON.parse(String(login?.body))).toEqual({
      email: "kamal@example.az",
      password: "correct horse battery",
    });
  });

  it("shows the server's error and stays on the page", async () => {
    fakeApi({ "POST /auth/login": () => apiError(401, "invalid_credentials") });
    renderApp("/login");

    type("Email", "kamal@example.az");
    type("Password", "wrong password!");
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect.");
    expect(screen.getByRole("heading", { name: "Log in" })).toBeInTheDocument();
  });

  it("offers a new link when the email is not confirmed yet", async () => {
    const api = fakeApi({
      "POST /auth/login": () => apiError(403, "email_not_verified"),
      "POST /auth/email-verification/resend": () => new Response(null, { status: 204 }),
    });
    renderApp("/login");

    type("Email", "kamal@example.az");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByText(/Please confirm your email first/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Send a new confirmation link" }));
    expect(await screen.findByText("We sent a new link. Check your email.")).toBeInTheDocument();
    expect(callsTo(api, "POST", "/auth/email-verification/resend")).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "Log in" })).toBeInTheDocument();
  });

  it("explains rate limiting", async () => {
    fakeApi({ "POST /auth/login": () => apiError(429, "rate_limited") });
    renderApp("/login");

    type("Email", "kamal@example.az");
    type("Password", "whatever password");
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/too many attempts/i);
  });

  it("sends logged-out visitors from the account page to login, then back", async () => {
    fakeApi({ "POST /auth/login": () => json(USER) });
    renderApp("/account");

    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
    type("Email", "kamal@example.az");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("heading", { name: "Hello, Kamal Aliyev" })).toBeInTheDocument();
  });
});

describe("Register", () => {
  it("checks the form before calling the API", async () => {
    const api = fakeApi();
    renderApp("/register");

    type("Full name", "Kamal Aliyev");
    type("Email", "not-an-email");
    type("Password", "short");
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Use at least 10 characters.")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true");
    expect(callsTo(api, "POST", "/auth/register")).toHaveLength(0);
  });

  it("shows a taken email next to the email field", async () => {
    fakeApi({ "POST /auth/register": () => apiError(409, "email_taken") });
    renderApp("/register");

    type("Full name", "Kamal Aliyev");
    type("Email", "kamal@example.az");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText(/already exists/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
  });

  it("creates the account and asks to confirm the email, without logging in", async () => {
    const api = fakeApi({
      "POST /auth/register": () => new Response(null, { status: 204 }),
      "POST /auth/email-verification/resend": () => new Response(null, { status: 204 }),
    });
    renderApp("/register");

    type("Full name", "  Kamal Aliyev ");
    type("Email", "kamal@example.az");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("heading", { name: "Check your email" })).toBeInTheDocument();
    expect(screen.getByText(/We sent a confirmation link to kamal@example.az/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Hello/ })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Send a new confirmation link" }));
    expect(await screen.findByText("We sent a new link. Check your email.")).toBeInTheDocument();
    const [resend] = callsTo(api, "POST", "/auth/email-verification/resend");
    expect(JSON.parse(String(resend?.body))).toEqual({ email: "kamal@example.az" });
    const [register] = callsTo(api, "POST", "/auth/register");
    expect(JSON.parse(String(register?.body))).toEqual({
      full_name: "Kamal Aliyev",
      email: "kamal@example.az",
      password: "correct horse battery",
      preferred_language: "en",
    });
  });
});

describe("Account page", () => {
  it("shows the user's details", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/account");

    expect(await screen.findByRole("heading", { name: "Hello, Kamal Aliyev" })).toBeInTheDocument();
    expect(screen.getByText("kamal@example.az")).toBeInTheDocument();
    expect(screen.getByText("Car owner")).toBeInTheDocument();
    expect(screen.getByText("10 December 2026")).toBeInTheDocument();
  });

  it("logs out with the CSRF token and returns home", async () => {
    setCsrfCookie("csrf-123");
    const api = fakeApi({
      "GET /auth/me": () => json(USER),
      "POST /auth/logout": () => new Response(null, { status: 204 }),
    });
    renderApp("/account");

    fireEvent.click(await screen.findByRole("button", { name: "Log out" }));

    expect(await screen.findByRole("link", { name: "Log in" })).toBeInTheDocument();
    const [logout] = callsTo(api, "POST", "/auth/logout");
    expect(logout?.headers).toMatchObject({ "X-CSRF-Token": "csrf-123" });
  });
});
