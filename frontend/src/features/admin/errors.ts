import { describeRepairError } from "@/features/repairs/errors";
import { ApiError } from "@/shared/api/client";

/** Messages for admin-only error codes; anything else falls back to the shared messages. */
const MESSAGES: Record<string, string> = {
  email_taken: "Another account already uses this owner email.",
  demo_garage: "Demo garages cannot be verified.",
  cannot_change_admin: "Admin accounts cannot be disabled here.",
  invalid_radius: "The service radius must be more than 0 and at most 500 km.",
  unknown_category: "One of the service categories no longer exists. Reload the page.",
  password_too_short: "The owner's password needs at least 10 characters.",
  password_too_long: "The owner's password can have at most 128 characters.",
  category_code_taken: "Another category already uses this code.",
  category_has_open_requests:
    "Customers have open requests in this category. Hide it once they are booked, cancelled or closed.",
  password_too_common: "The owner's password is too common. Choose another.",
};

export function describeAdminError(error: unknown): string {
  if (error instanceof ApiError && MESSAGES[error.code]) return MESSAGES[error.code] ?? "";
  return describeRepairError(error);
}
