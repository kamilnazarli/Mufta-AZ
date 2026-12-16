import { describeRepairError } from "@/features/repairs/errors";
import { i18n, N_ } from "@/i18n";
import { ApiError } from "@/shared/api/client";

/** Messages for admin-only error codes; anything else falls back to the shared messages. */
const MESSAGES: Record<string, string> = {
  email_taken: N_("Another account already uses this owner email."),
  demo_garage: N_("Demo garages cannot be verified."),
  cannot_change_admin: N_("Admin accounts cannot be disabled here."),
  invalid_radius: N_("The service radius must be more than 0 and at most 500 km."),
  unknown_category: N_("One of the service categories no longer exists. Reload the page."),
  password_too_short: N_("The owner's password needs at least 10 characters."),
  password_too_long: N_("The owner's password can have at most 128 characters."),
  category_code_taken: N_("Another category already uses this code."),
  category_has_open_requests:
    N_("Customers have open requests in this category. Hide it once they are booked, cancelled or closed."),
  password_too_common: N_("The owner's password is too common. Choose another."),
};

export function describeAdminError(error: unknown): string {
  const known = error instanceof ApiError ? MESSAGES[error.code] : undefined;
  if (known) return i18n.t(known);
  return describeRepairError(error);
}
