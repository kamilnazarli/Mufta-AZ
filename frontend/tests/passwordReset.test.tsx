import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { apiError, callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

function type(label: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

const noContent = () => new Response(null, { status: 204 });

describe("Forgot password", () => {
  it("is linked from the login page", async () => {
    fakeApi();
    renderApp("/login");

    fireEvent.click(await screen.findByRole("link", { name: "Forgot password?" }));

    expect(await screen.findByRole("heading", { name: "Forgot your password?" })).toBeInTheDocument();
  });

  it("sends the email and shows the same message whether or not the account exists", async () => {
    const api = fakeApi({ "POST /auth/password-reset/request": noContent });
    renderApp("/forgot-password");

    type("Email", " kamal@example.az ");
    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));

    expect(await screen.findByRole("heading", { name: "Check your email" })).toBeInTheDocument();
    expect(screen.getByText(/If an account uses kamal@example\.az/)).toBeInTheDocument();
    const [call] = callsTo(api, "POST", "/auth/password-reset/request");
    expect(JSON.parse(String(call?.body))).toEqual({ email: "kamal@example.az" });
  });

  it("checks the email before calling the API", async () => {
    const api = fakeApi();
    renderApp("/forgot-password");

    type("Email", "not-an-email");
    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Enter a valid email address.");
    expect(callsTo(api, "POST", "/auth/password-reset/request")).toHaveLength(0);
  });

  it("explains rate limiting", async () => {
    fakeApi({ "POST /auth/password-reset/request": () => apiError(429, "rate_limited") });
    renderApp("/forgot-password");

    type("Email", "kamal@example.az");
    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/too many attempts/i);
  });
});

describe("Reset password", () => {
  it("sets the new password with the token from the link", async () => {
    const api = fakeApi({ "POST /auth/password-reset/confirm": noContent });
    renderApp("/reset-password#token=abc123");

    type("New password", "a brand new passphrase");
    fireEvent.click(await screen.findByRole("button", { name: "Set new password" }));

    expect(await screen.findByRole("heading", { name: "Password changed" })).toBeInTheDocument();
    const [call] = callsTo(api, "POST", "/auth/password-reset/confirm");
    expect(JSON.parse(String(call?.body))).toEqual({
      token: "abc123",
      new_password: "a brand new passphrase",
    });
  });

  it("checks the password length before calling the API", async () => {
    const api = fakeApi();
    renderApp("/reset-password#token=abc123");

    type("New password", "short");
    fireEvent.click(await screen.findByRole("button", { name: "Set new password" }));

    expect(await screen.findByText("Use at least 10 characters.")).toBeInTheDocument();
    expect(callsTo(api, "POST", "/auth/password-reset/confirm")).toHaveLength(0);
  });

  it("explains an expired link and offers a new one", async () => {
    fakeApi({ "POST /auth/password-reset/confirm": () => apiError(422, "token_invalid") });
    renderApp("/reset-password#token=old");

    type("New password", "a brand new passphrase");
    fireEvent.click(await screen.findByRole("button", { name: "Set new password" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("This link is invalid or has expired.");
    expect(screen.getByRole("link", { name: "Request a new link" })).toHaveAttribute("href", "/forgot-password");
  });

  it("shows a common-password error on the field", async () => {
    fakeApi({ "POST /auth/password-reset/confirm": () => apiError(422, "password_too_common") });
    renderApp("/reset-password#token=abc123");

    type("New password", "password1234");
    fireEvent.click(await screen.findByRole("button", { name: "Set new password" }));

    expect(await screen.findByText("This password is too common. Choose another.")).toBeInTheDocument();
  });

  it("explains a link without a token", async () => {
    fakeApi();
    renderApp("/reset-password");

    expect(await screen.findByRole("heading", { name: "Link not valid" })).toBeInTheDocument();
  });
});

describe("Verify email", () => {
  it("confirms the address from the link without logging in", async () => {
    const api = fakeApi({ "POST /auth/email-verification/confirm": noContent });
    renderApp("/verify-email#token=xyz789");

    expect(await screen.findByRole("heading", { name: "Email confirmed" })).toBeInTheDocument();
    const calls = callsTo(api, "POST", "/auth/email-verification/confirm");
    expect(calls).toHaveLength(1);
    expect(JSON.parse(String(calls[0]?.body))).toEqual({ token: "xyz789" });
    expect(screen.getByText("Thank you. Your email address is confirmed.")).toBeInTheDocument();
  });

  it("explains an invalid link", async () => {
    fakeApi({ "POST /auth/email-verification/confirm": () => apiError(422, "token_invalid") });
    renderApp("/verify-email#token=old");

    expect(await screen.findByRole("heading", { name: "Link not valid" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("This link is invalid or has expired.");
  });
});

describe("Unconfirmed email banner", () => {
  const unverified = { ...USER, email_verified: false };

  it("shows on the account page and sends a new link", async () => {
    const api = fakeApi({
      "GET /auth/me": () => json(unverified),
      "POST /auth/email-verification/send": noContent,
    });
    renderApp("/account");

    expect(await screen.findByText("Your email is not confirmed yet.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Send the link again" }));

    expect(await screen.findByText("We sent a new link. Check your inbox and spam folder.")).toBeInTheDocument();
    expect(callsTo(api, "POST", "/auth/email-verification/send")).toHaveLength(1);
  });

  it("is hidden once the email is confirmed", async () => {
    fakeApi({ "GET /auth/me": () => json(USER) });
    renderApp("/account");

    expect(await screen.findByRole("heading", { name: "Hello, Kamal Aliyev" })).toBeInTheDocument();
    expect(screen.queryByText("Your email is not confirmed yet.")).not.toBeInTheDocument();
  });
});
