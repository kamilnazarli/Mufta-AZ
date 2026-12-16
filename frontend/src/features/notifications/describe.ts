import type { Role } from "@/features/accounts/api";
import { i18n } from "@/i18n";

import type { AppNotification } from "./api";

/** The sentence and link for one notification. Garage staff open bookings in their workspace. */
export function describeNotification(n: AppNotification, role: Role): { text: string; to: string | null } {
  const p = n.payload;
  const title = `“${p.title ?? i18n.t("your repair")}”`;
  const t = (key: string, values: Record<string, unknown> = {}) => i18n.t(key, { title, ...values });
  const booking =
    p.booking_id == null
      ? null
      : role === "GARAGE_STAFF" && p.garage_id
        ? `/garage/${p.garage_id}/bookings/${p.booking_id}`
        : `/bookings/${p.booking_id}`;

  switch (n.kind) {
    case "REQUEST_RECEIVED":
      return { text: t("New repair request: {{title}}"), to: p.garage_id ? `/garage/${p.garage_id}/requests/${p.request_id}` : null };
    case "OFFER_RECEIVED":
      return { text: t("{{garage}} sent an offer for {{title}}", { garage: p.garage_name ?? i18n.t("A garage") }), to: `/requests/${p.request_id}` };
    case "BOOKING_STATUS":
      return { text: statusText(p.status, t), to: booking };
    case "PROGRESS_POSTED":
      return { text: t("The garage posted an update on {{title}}"), to: booking };
    case "EXTRA_WORK_PROPOSED":
      return { text: t("The garage proposes extra work on {{title}}. Approve or reject it."), to: booking };
    case "EXTRA_WORK_DECIDED":
      return { text: p.approved ? t("The customer approved your extra work on {{title}}") : t("The customer rejected your extra work on {{title}}"), to: booking };
    case "REVIEW_RECEIVED":
      return { text: t("New {{rating}}-star review for {{title}}", { rating: p.rating ?? "" }), to: booking };
    case "MESSAGE_RECEIVED":
      return {
        text: t("New message from {{name}}", { name: p.sender_name ?? i18n.t("someone") }),
        to: p.conversation_id ? `/messages/${p.conversation_id}` : "/messages",
      };
    case "POST_COMMENTED":
      return { text: t("{{name}} commented on your post {{title}}", { name: p.sender_name ?? i18n.t("Someone") }), to: p.post_id ? `/community/${p.post_id}` : null };
  }
}

function statusText(status: string | undefined, t: (key: string) => string): string {
  switch (status) {
    case "CONFIRMED":
      return t("Your offer was accepted: {{title}} is booked");
    case "IN_REPAIR":
      return t("Repair in progress: {{title}}");
    case "AWAITING_CONFIRMATION":
      return t("The garage marked {{title}} done. Confirm it or report a problem.");
    case "COMPLETED":
      return t("{{title}} is completed");
    case "DISPUTED":
      return t("The customer reported a problem with {{title}}");
    default:
      return t("{{title}} was updated");
  }
}
