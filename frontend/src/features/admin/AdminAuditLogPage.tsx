import { useState } from "react";
import { Link, Navigate } from "react-router";

import { Button } from "@/components/ui/button";
import type { User } from "@/features/accounts/api";
import { usePagedList } from "@/features/garages/usePagedList";
import { Empty, Page, SelectField, formatDateTime } from "@/features/repairs/ui";

import { AdminNav } from "./AdminNav";
import { auditApi } from "./api";
import type { AuditEntityType, AuditEntry, AuditFilter } from "./api";
import { describeAdminError } from "./errors";

const ENTITY_TYPES: Record<AuditEntityType, string> = {
  garage: "Garages",
  user: "Users",
  review: "Reviews",
  community_report: "Community reports",
  dispute: "Disputes",
  service_category: "Service categories",
};

const ACTIONS: Record<string, string> = {
  "garage.created": "created the garage",
  "garage.verified": "verified the garage",
  "garage.suspended": "suspended the garage",
  "garage.services_set": "changed the services of",
  "garage.profile_updated": "changed the profile of",
  "garage.hours_set": "changed the working hours of",
  "garage.requests_paused": "paused new requests for",
  "garage.requests_resumed": "resumed new requests for",
  "user.disabled": "disabled the account",
  "user.enabled": "enabled the account",
  "review.hidden": "hid a review",
  "review.shown": "showed a review again",
  "community_report.resolved": "decided a community report",
  "community_report.content_shown": "showed reported content again",
  "dispute.resolved": "resolved a dispute",
  "service_category.created": "added the service category",
  "service_category.updated": "changed the service category",
  "service_category.hidden": "hid the service category",
  "service_category.shown": "showed the service category again",
};

const text = (value: unknown): string | null => (typeof value === "string" && value !== "" ? value : null);

/** One line for an entry: who did what, plus the note or reason when there is one. */
export function describeAuditEntry(entry: AuditEntry): { summary: string; note: string | null; to: string | null } {
  const who = entry.actor_name ?? (entry.actor_id ? "An admin" : "The command-line tool");
  const what = ACTIONS[entry.action] ?? entry.action;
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
              : null;
  return { summary, note: text(d.reason) ?? text(d.note), to };
}

/** /admin/audit-log: every admin action and garage owners' profile changes, newest first. Admins only (the API enforces it). */
export function AdminAuditLogPage({ user }: { user: User }) {
  const [entityType, setEntityType] = useState<AuditEntityType | "">("");
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page title="Audit log" intro="Who changed what, and why. Entries cannot be edited or removed.">
      <AdminNav />
      <div className="max-w-64">
        <SelectField label="Show" value={entityType} onChange={(e) => setEntityType(e.target.value as AuditEntityType | "")}>
          <option value="">Everything</option>
          {(Object.keys(ENTITY_TYPES) as AuditEntityType[]).map((t) => (
            <option key={t} value={t}>
              {ENTITY_TYPES[t]}
            </option>
          ))}
        </SelectField>
      </div>
      <AuditList filter={{ entityType }} links />
    </Page>
  );
}

/** The history of one record (e.g. on a garage's admin page). */
export function AuditHistory({ entityId }: { entityId: string }) {
  return <AuditList filter={{ entityId }} links={false} />;
}

function AuditList({ filter, links }: { filter: AuditFilter; links: boolean }) {
  const list = usePagedList<AuditEntry>(`audit:${JSON.stringify(filter)}`, (offset, signal) =>
    auditApi.list(filter, offset, { signal }),
  );
  if (list.status === "loading") return <p role="status">Loading…</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeAdminError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>Nothing recorded yet.</Empty>;
  return (
    <>
      <ol className="grid gap-2">
        {list.items.map((entry) => {
          const { summary, note, to } = describeAuditEntry(entry);
          return (
            <li key={entry.id} className="rounded-xl border border-slate-200 bg-white px-4 py-3">
              <p>
                {links && to ? (
                  <Link to={to} className="text-sky-800 hover:underline">
                    {summary}
                  </Link>
                ) : (
                  summary
                )}
              </p>
              {note ? <p className="text-sm text-slate-700">“{note}”</p> : null}
              <p className="text-xs text-slate-500">{formatDateTime(entry.created_at)}</p>
            </li>
          );
        })}
      </ol>
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          Show more
        </Button>
      ) : null}
    </>
  );
}
