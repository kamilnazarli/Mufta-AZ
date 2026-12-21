import { i18n, N_ } from "@/i18n";
import { ApiError } from "@/shared/api/client";

/** Which form field a server error belongs to, if any. */
export type ErrorField = "email" | "password" | "full_name" | "form";

const MESSAGES: Record<string, { field: ErrorField; text: string }> = {
  invalid_credentials: { field: "form", text: N_("Email or password is incorrect.") },
  contact_info_not_allowed: {
    field: "form",
    text: N_(
      "Phone numbers, emails, links, messenger apps (WhatsApp, Telegram…) and addresses can't be shared on Mufta.az. Remove them and try again.",
    ),
  },
  account_disabled: { field: "form", text: N_("This account has been disabled. Please contact support.") },
  email_taken: { field: "email", text: N_("An account with this email already exists. Try logging in.") },
  password_too_short: { field: "password", text: N_("Use at least 10 characters.") },
  password_too_long: { field: "password", text: N_("Use at most 128 characters.") },
  password_too_common: { field: "password", text: N_("This password is too common. Choose another.") },
  token_invalid: {
    field: "form",
    text: N_("This link is invalid or has expired. Please request a new one."),
  },
  email_not_verified: {
    field: "form",
    text: N_("Please confirm your email first. Open the link we sent you, then log in."),
  },
  email_already_verified: { field: "form", text: N_("Your email is already confirmed.") },
  rate_limited: { field: "form", text: N_("Too many attempts. Please wait a few minutes and try again.") },
  validation_error: { field: "form", text: N_("Please check the details you entered.") },
  csrf_failed: { field: "form", text: N_("Your session could not be verified. Reload the page and try again.") },
  not_authenticated: { field: "form", text: N_("Please log in and try again.") },
  not_found: { field: "form", text: N_("This item no longer exists.") },
  location_outside_azerbaijan: {
    field: "form",
    text: N_("That location is outside Azerbaijan. Mufta.az works with locations in Azerbaijan."),
  },
  location_required: { field: "form", text: N_("Share or pick your location to sort by distance.") },
  unknown_category: { field: "form", text: N_("That service category does not exist.") },
  location_incomplete: { field: "form", text: N_("The location was incomplete. Pick it again.") },
};

export function describeError(error: unknown): { field: ErrorField; text: string } {
  if (error instanceof ApiError) {
    const known = MESSAGES[error.code];
    if (known) return { field: known.field, text: i18n.t(known.text) };
  }
  return { field: "form", text: i18n.t("Something went wrong. Please try again.") };
}
