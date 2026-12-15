import type { Role } from "@/features/accounts/api";

import type { AppNotification } from "./api";

/** The sentence and link for one notification. Garage staff open bookings in their workspace. */
export function describeNotification(n: AppNotification, role: Role): { text: string; to: string | null } {
  const p = n.payload;
  const title = `“${p.title ?? "your repair"}”`;
  const booking =
    p.booking_id == null
      ? null
      : role === "GARAGE_STAFF" && p.garage_id
        ? `/garage/${p.garage_id}/bookings/${p.booking_id}`
        : `/bookings/${p.booking_id}`;

  switch (n.kind) {
    case "REQUEST_RECEIVED":
      return { text: `New repair request: ${title}`, to: p.garage_id ? `/garage/${p.garage_id}/requests/${p.request_id}` : null };
    case "OFFER_RECEIVED":
      return { text: `${p.garage_name ?? "A garage"} sent an offer for ${title}`, to: `/requests/${p.request_id}` };
    case "BOOKING_STATUS":
      return { text: statusText(p.status, title), to: booking };
    case "PROGRESS_POSTED":
      return { text: `The garage posted an update on ${title}`, to: booking };
    case "EXTRA_WORK_PROPOSED":
      return { text: `The garage proposes extra work on ${title}. Approve or reject it.`, to: booking };
    case "EXTRA_WORK_DECIDED":
      return { text: `The customer ${p.approved ? "approved" : "rejected"} your extra work on ${title}`, to: booking };
    case "REVIEW_RECEIVED":
      return { text: `New ${p.rating ?? ""}-star review for ${title}`, to: booking };
    case "MESSAGE_RECEIVED":
      return {
        text: `New message from ${p.sender_name ?? "someone"}`,
        to: p.conversation_id ? `/messages/${p.conversation_id}` : "/messages",
      };
    case "POST_COMMENTED":
      return { text: `${p.sender_name ?? "Someone"} commented on your post ${title}`, to: p.post_id ? `/community/${p.post_id}` : null };
  }
}

function statusText(status: string | undefined, title: string): string {
  switch (status) {
    case "CONFIRMED":
      return `Your offer was accepted: ${title} is booked`;
    case "IN_REPAIR":
      return `Repair in progress: ${title}`;
    case "AWAITING_CONFIRMATION":
      return `The garage marked ${title} done. Confirm it or report a problem.`;
    case "COMPLETED":
      return `${title} is completed`;
    case "DISPUTED":
      return `The customer reported a problem with ${title}`;
    default:
      return `${title} was updated`;
  }
}
