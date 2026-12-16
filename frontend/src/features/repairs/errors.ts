import { describeError } from "@/features/accounts/errorMessages";
import { ApiError } from "@/shared/api/client";

/** Messages for repair-workflow error codes; anything else falls back to the shared messages. */
const MESSAGES: Record<string, string> = {
  invalid_vehicle: "Choose one of your cars.",
  invalid_category: "Choose a service category.",
  no_garages: "Choose at least one garage.",
  too_many_garages: "You chose too many garages for one request.",
  garage_not_eligible:
    "One of the garages can no longer take this request. Search for garages again and choose again.",
  invalid_state_transition: "This action is no longer possible. Reload the page to see the latest status.",
  request_not_open: "This request no longer takes offers.",
  quotation_exists: "Your garage already has an offer on this request. Withdraw it to send a new one.",
  quotation_not_available: "This offer is no longer available.",
  quote_already_accepted: "Another offer was already accepted for this request.",
  invalid_appointment: "Choose one of the offered times, in the next 60 days.",
  total_not_positive: "The total must be more than 0 AZN.",
  additional_work_pending: "The customer has not answered your extra-work proposal yet.",
  proposal_pending: "Wait for the customer to answer the current proposal.",
  proposal_already_decided: "This proposal was already answered or withdrawn.",
  dispute_exists: "This repair is already being reviewed.",
  dispute_resolved: "This dispute was already resolved.",
  booking_closed: "This booking is completed.",
  booking_not_completed: "You can review the garage once the repair is completed.",
  request_has_offers: "A garage already sent an offer, so this request can no longer be edited.",
  report_resolved: "This report was already decided.",
  review_exists: "You already reviewed this repair.",
  conversation_blocked: "This conversation is blocked.",
  not_blocked_by_you: "Only the side that blocked this conversation can unblock it.",
  not_author: "Only the author can delete this.",
  cannot_message_self: "You cannot message yourself or your own garage.",
  forbidden: "Your account cannot do this.",
  rate_limited: "You have sent many requests recently. Please try again later.",
};

export function describeRepairError(error: unknown): string {
  if (error instanceof ApiError && MESSAGES[error.code]) return MESSAGES[error.code] ?? "";
  return describeError(error).text;
}
