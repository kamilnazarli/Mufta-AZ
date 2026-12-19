/** Booking information shared by the customer, garage and admin booking pages. */

import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { N_ } from "@/i18n";
import type { Booking, BookingEvent, BookingStatus, Photo, Proposal } from "./api";
import { KIND_LABEL, trimQty } from "./quoteLines";
import { QuoteCard } from "./RequestDetailPage";
import { formatDateTime } from "./format";
import { PhotoGallery } from "./photos";
import { Amount, Card, Detail, StatusBadge } from "./ui";

export function BookingSummary({ booking, audience }: { booking: Booking; audience: "customer" | "garage" | "admin" }) {
  const { t } = useTranslation();
  const { request } = booking;
  return (
    <Card title={t("Booking")}>
      <dl className="grid gap-4 sm:grid-cols-2">
        <Detail term={t("Status")}>
          <StatusBadge status={booking.status} />
        </Detail>
        <Detail term={t("Start")}>{booking.scheduled_for ? formatDateTime(booking.scheduled_for) : t("Not set")}</Detail>
        {audience !== "garage" ? <Detail term={t("Garage")}>{booking.garage?.name ?? "—"}</Detail> : null}
        {audience !== "customer" ? <Detail term={t("Customer")}>{booking.customer_name}</Detail> : null}
        <Detail term={t("Car")}>
          {request.vehicle
            ? `${request.vehicle.make} ${request.vehicle.model} (${request.vehicle.year})${request.vehicle.plate_number ? ` · ${request.vehicle.plate_number}` : ""}`
            : "—"}
        </Detail>
        <Detail term={t("Location")}>
          {request.district}
          {request.address_details ? `, ${request.address_details}` : ""}
        </Detail>
        {audience === "customer" && booking.garage ? (
          <Detail term={t("Garage contact")}>
            {booking.garage.address_line}, {booking.garage.city}
            {booking.garage.phone ? ` · ${booking.garage.phone}` : ""}
          </Detail>
        ) : null}
        <div className="sm:col-span-2">
          <Detail term={t("Problem")}>
            <span className="whitespace-pre-line">{request.symptoms}</span>
          </Detail>
        </div>
      </dl>
      <dl className="mt-5 grid grid-cols-3 gap-3 rounded-lg bg-slate-50 p-3">
        <Detail term={t("Offer")}>
          <Amount money={booking.agreed_price.quotation_total} />
        </Detail>
        <Detail term={t("Approved extra work")}>
          <Amount money={booking.agreed_price.approved_extra} />
        </Detail>
        <Detail term={t("Agreed total")}>
          <Amount money={booking.agreed_price.total} className="font-semibold" />
        </Detail>
      </dl>
    </Card>
  );
}

export function AcceptedOffer({ booking }: { booking: Booking }) {
  const { t } = useTranslation();
  return (
    <Card title={t("Accepted offer")}>
      <QuoteCard quote={booking.quotation} />
    </Card>
  );
}

export function ProposalCard({
  proposal,
  actions,
  onRemovePhoto,
}: {
  proposal: Proposal;
  actions?: ReactNode;
  /** Garage only, while the customer has not answered. */
  onRemovePhoto?: (photo: Photo) => void;
}) {
  const { t } = useTranslation();
  const pending = proposal.status === "PENDING";
  return (
    <article
      className={`rounded-xl border p-4 ${pending ? "border-amber-300 bg-amber-50/50" : "border-slate-200"}`}
      aria-label={t("Extra work proposal")}
    >
      <header className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">{t("Extra work")} · {formatDateTime(proposal.created_at)}</p>
        <StatusBadge status={proposal.status} />
      </header>
      <p className="mt-2 text-sm whitespace-pre-line">{proposal.reason}</p>
      <ul className="mt-3 grid gap-1 text-sm">
        {proposal.items.map((item, i) => (
          <li key={i} className="flex justify-between gap-3 border-t border-slate-100 pt-1">
            <span>
              <span className="mr-1 text-xs text-slate-500">{t(KIND_LABEL[item.kind])}</span>
              {item.description} × {trimQty(item.quantity)}
            </span>
            <Amount money={item.line_total} />
          </li>
        ))}
      </ul>
      <p className="mt-2 flex justify-between font-semibold">
        <span>{t("Extra total")}</span>
        <Amount money={proposal.total} />
      </p>
      {proposal.photos.length ? (
        <div className="mt-3">
          <PhotoGallery photos={proposal.photos} onRemove={onRemovePhoto} />
        </div>
      ) : null}
      {proposal.decision_note ? (
        <p className="mt-2 text-sm text-slate-600">{t("Note: {{note}}", { note: proposal.decision_note })}</p>
      ) : null}
      {actions}
    </article>
  );
}

const STATUS_TEXT: Record<BookingStatus, string> = {
  CONFIRMED: N_("Booked"),
  IN_REPAIR: N_("Repair started"),
  AWAITING_CONFIRMATION: N_("Garage marked the repair done"),
  DISPUTED: N_("Customer reported a problem"),
  COMPLETED: N_("Completed"),
};

const ACTOR: Record<BookingEvent["actor_role"], string> = {
  GARAGE: N_("by the garage"),
  CUSTOMER: N_("by the customer"),
  ADMIN: N_("by a Mufta.az admin"),
  SYSTEM: N_("automatically"),
};

/** Status changes and progress notes with their photos, oldest first. */
export function Timeline({
  booking,
  onRemovePhoto,
}: {
  booking: Booking;
  /** Garage only, until the booking is completed. */
  onRemovePhoto?: (updateId: string, photo: Photo) => void;
}) {
  const { t } = useTranslation();
  const entries = [
    ...booking.events.map((e) => ({
      at: e.created_at,
      title: t(STATUS_TEXT[e.to_status]),
      body: e.note,
      by: t(ACTOR[e.actor_role]),
      updateId: null as string | null,
      photos: [] as Photo[],
    })),
    ...booking.progress.map((p) => ({
      at: p.created_at,
      title: t("Progress update"),
      body: p.message,
      by: t("by {{name}}", { name: p.author_name }),
      updateId: p.id as string | null,
      photos: p.photos,
    })),
  ].sort((a, b) => a.at.localeCompare(b.at));

  return (
    <Card title={t("Repair progress")}>
      <ol className="grid gap-4 border-l-2 border-slate-200 pl-4">
        {entries.map((entry, i) => (
          <li key={i} className="relative">
            <span aria-hidden="true" className="absolute top-1.5 -left-[1.4rem] size-2.5 rounded-full bg-sky-500" />
            <p className="font-medium">
              {entry.title} <span className="text-sm font-normal text-slate-500">· {entry.by} · {formatDateTime(entry.at)}</span>
            </p>
            {entry.body ? <p className="mt-0.5 text-sm whitespace-pre-line text-slate-700">{entry.body}</p> : null}
            {entry.photos.length ? (
              <div className="mt-2">
                <PhotoGallery
                  photos={entry.photos}
                  onRemove={onRemovePhoto && entry.updateId ? (photo) => onRemovePhoto(entry.updateId ?? "", photo) : undefined}
                />
              </div>
            ) : null}
          </li>
        ))}
      </ol>
    </Card>
  );
}

export function DisputeCard({ booking }: { booking: Booking }) {
  const { t } = useTranslation();
  const dispute = booking.dispute;
  if (!dispute) return null;
  return (
    <Card title={t("Reported problem")} tone={dispute.status === "OPEN" ? "attention" : "default"}>
      <p className="text-sm whitespace-pre-line">{dispute.reason}</p>
      <p className="mt-2 text-sm text-slate-600">{t("Reported {{date}}", { date: formatDateTime(dispute.created_at) })}</p>
      {dispute.status === "OPEN" ? (
        <p className="mt-3 font-medium text-red-800">{t("A Mufta.az admin is reviewing this.")}</p>
      ) : (
        <p className="mt-3">
          <span className="font-medium">
            {dispute.resolution === "COMPLETED" ? t("Decision: repair accepted as completed") : t("Decision: sent back to repair")}
          </span>
          {dispute.resolution_note ? ` — ${dispute.resolution_note}` : ""}
        </p>
      )}
    </Card>
  );
}
