import { i18n, N_ } from "@/i18n";

import type { AuditEntry } from "./api";

const ACTIONS: Record<string, string> = {
  "garage.created": N_("created the garage"),
  "garage.verified": N_("verified the garage"),
  "garage.suspended": N_("suspended the garage"),
  "garage.services_set": N_("changed the services of"),
  "garage.profile_updated": N_("changed the profile of"),
  "garage.photo_added": N_("added a photo to"),
  "garage.photo_removed": N_("removed a photo from"),
  "garage.hours_set": N_("changed the working hours of"),
  "garage.requests_paused": N_("paused new requests for"),
  "garage.requests_resumed": N_("resumed new requests for"),
  "user.disabled": N_("disabled the account"),
  "user.enabled": N_("enabled the account"),
  "review.hidden": N_("hid a review"),
  "review.shown": N_("showed a review again"),
  "community_report.resolved": N_("decided a community report"),
  "community_report.content_shown": N_("showed reported content again"),
  "community_report.deleted": N_("deleted a community report"),
  "dispute.resolved": N_("resolved a dispute"),
  "service_category.created": N_("added the service category"),
  "service_category.updated": N_("changed the service category"),
  "service_category.hidden": N_("hid the service category"),
  "service_category.shown": N_("showed the service category again"),
  "kb_article.created": N_("added the help article"),
  "kb_article.updated": N_("changed the help article"),
  "kb_article.published": N_("published the help article"),
  "kb_article.archived": N_("archived the help article"),
  "message.contact_blocked": N_("tried to share contact details in a chat"),
};

const text = (value: unknown): string | null => (typeof value === "string" && value !== "" ? value : null);

/** One line for an entry: who did what, plus the note or reason when there is one. */
export function describeAuditEntry(entry: AuditEntry): { summary: string; note: string | null; to: string | null } {
  const who = entry.actor_name ?? (entry.actor_id ? i18n.t("An admin") : i18n.t("The command-line tool"));
  const action = ACTIONS[entry.action];
  const what = action ? i18n.t(action) : entry.action;
  const d = entry.details;
  const name = text(d.name) ?? (entry.entity_type === "service_category" ? text(d.code) : null);
  const resolution = text(d.resolution);
  const summary = [who, what, name ? `“${name}”` : null, resolution ? `(${resolution.toLowerCase().replace(/_/g, " ")})` : null]
    .filter(Boolean)
    .join(" ");
  const to =
    entry.entity_type === "garage"
      ? `/admin/garages/${entry.entity_id}`
      : entry.entity_type === "dispute"
        ? "/admin/disputes"
        : entry.entity_type === "review"
          ? "/admin/reviews"
          : entry.entity_type === "community_report"
            ? "/admin/reports"
            : entry.entity_type === "service_category"
              ? "/admin/categories"
              : entry.entity_type === "kb_article"
                ? "/admin/help-articles"
                : null;
  // A refused chat message keeps only the kinds of contact details found ("phone, email").
  const kinds = Array.isArray(d.kinds) ? d.kinds.filter((k): k is string => typeof k === "string").join(", ") : null;
  return { summary, note: text(d.reason) ?? text(d.note) ?? text(kinds), to };
}
