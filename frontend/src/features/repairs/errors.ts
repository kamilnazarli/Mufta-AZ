import { describeError } from "@/features/accounts/errorMessages";
import { i18n, N_ } from "@/i18n";
import { ApiError } from "@/shared/api/client";

/** Messages for repair-workflow error codes; anything else falls back to the shared messages. */
const MESSAGES: Record<string, string> = {
  invalid_vehicle: N_("Choose one of your cars."),
  invalid_category: N_("Choose a service category."),
  no_garages: N_("Choose at least one garage."),
  too_many_garages: N_("You chose too many garages for one request."),
  garage_not_eligible:
    N_("One of the garages can no longer take this request. Search for garages again and choose again."),
  invalid_state_transition: N_("This action is no longer possible. Reload the page to see the latest status."),
  request_not_open: N_("This request no longer takes offers."),
  quotation_exists: N_("Your garage already has an offer on this request. Withdraw it to send a new one."),
  quotation_not_available: N_("This offer is no longer available."),
  garage_suspended: N_("This garage is suspended on Mufta.az and can no longer be booked. Choose another offer."),
  quote_already_accepted: N_("Another offer was already accepted for this request."),
  invalid_appointment: N_("Choose one of the offered times, in the next 60 days."),
  total_not_positive: N_("The total must be more than 0 AZN."),
  additional_work_pending: N_("The customer has not answered your extra-work proposal yet."),
  proposal_pending: N_("Wait for the customer to answer the current proposal."),
  proposal_already_decided: N_("This proposal was already answered or withdrawn."),
  dispute_exists: N_("This repair is already being reviewed."),
  dispute_resolved: N_("This dispute was already resolved."),
  booking_closed: N_("This booking is completed."),
  booking_not_completed: N_("You can review the garage once the repair is completed."),
  request_has_offers: N_("A garage already sent an offer, so this request can no longer be edited."),
  photo_too_large: N_("This photo is too large. Each photo can be at most 10 MB."),
  unsupported_photo: N_("This file is not a JPEG, PNG or WebP photo."),
  too_many_photos: N_("A request can have at most 10 photos."),
  photo_missing: N_("Choose a photo to upload."),
  length_required: N_("The photo could not be sent. Please try again."),
  storage_unavailable: N_("Photos cannot be saved right now. Please try again later."),
  report_resolved: N_("This report was already decided."),
  review_exists: N_("You already reviewed this repair."),
  contact_info_not_allowed: N_(
    "Phone numbers, emails, links, messenger apps (WhatsApp, Telegram…) and addresses can't be shared on Mufta.az. Remove them and try again.",
  ),
  conversation_blocked: N_("This conversation is blocked."),
  not_blocked_by_you: N_("Only the side that blocked this conversation can unblock it."),
  not_author: N_("Only the author can delete this."),
  cannot_message_self: N_("You cannot message yourself or your own garage."),
  forbidden: N_("Your account cannot do this."),
  rate_limited: N_("You have sent many requests recently. Please try again later."),
};

export function describeRepairError(error: unknown): string {
  const known = error instanceof ApiError ? MESSAGES[error.code] : undefined;
  if (known) return i18n.t(known);
  return describeError(error).text;
}
