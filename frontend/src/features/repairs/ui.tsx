/** Building blocks shared by the request, offer, booking and dispute pages. */

import { useId } from "react";
import type { ComponentProps, ReactNode } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { i18n, N_ } from "@/i18n";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Money } from "@/features/garages/api";
import { bakuFormat, formatMoney } from "@/features/garages/format";
import { cn } from "@/lib/utils";
import { ApiError } from "@/shared/api/client";
import type { Resource } from "@/shared/api/useResource";

import type { BookingStatus, ProposalStatus, QuotationStatus, RequestStatus } from "./api";
import { describeRepairError } from "./errors";

export function Page({
  title,
  intro,
  back,
  actions,
  children,
}: {
  title: string;
  intro?: ReactNode;
  back?: { to: string; label: string };
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="flex-1 bg-slate-50">
      <div className="mx-auto max-w-5xl px-5 py-10 md:py-14">
        {back ? (
          <Link to={back.to} className="text-sm text-sky-700 underline-offset-4 hover:underline">
            ← {back.label}
          </Link>
        ) : null}
        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
            {intro ? <div className="mt-2 text-slate-600">{intro}</div> : null}
          </div>
          {actions}
        </div>
        <div className="mt-8 grid gap-6">{children}</div>
      </div>
    </div>
  );
}

export function Card({
  title,
  children,
  className,
  tone = "default",
}: {
  title?: ReactNode;
  children: ReactNode;
  className?: string;
  tone?: "default" | "attention";
}) {
  return (
    <section
      className={cn(
        "rounded-2xl border bg-white p-5 sm:p-6",
        tone === "attention" ? "border-amber-300 ring-2 ring-amber-100" : "border-slate-200",
        className,
      )}
    >
      {title ? <h2 className="mb-4 text-lg font-semibold">{title}</h2> : null}
      {children}
    </section>
  );
}

/** Loading, error (with retry) and ready states for one API resource. */
export function Loaded<T>({ resource, children }: { resource: Resource<T>; children: (data: T) => ReactNode }) {
  const { t } = useTranslation();
  if (resource.status === "loading") {
    return (
      <p role="status" className="py-10 text-center text-slate-500">
        {t("Loading…")}
      </p>
    );
  }
  if (resource.status === "error") {
    const notFound = resource.error instanceof ApiError && resource.error.status === 404;
    return (
      <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-5 text-red-900">
        <p>{notFound ? t("This page does not exist or is not yours.") : describeRepairError(resource.error)}</p>
        {notFound ? null : (
          <Button variant="outline" className="mt-3" onClick={resource.reload}>
            {t("Try again")}
          </Button>
        )}
      </div>
    );
  }
  return <>{children(resource.data)}</>;
}

export function Amount({ money, className }: { money: Money; className?: string }) {
  return <span className={cn("tabular-nums", className)}>{formatMoney(money)}</span>;
}

type AnyStatus = RequestStatus | QuotationStatus | BookingStatus | ProposalStatus | "OPEN_DISPUTE";

const STATUS: Record<AnyStatus, { label: string; tone: string }> = {
  OPEN: { label: N_("Waiting for offers"), tone: "bg-sky-100 text-sky-800" },
  BOOKED: { label: N_("Booked"), tone: "bg-indigo-100 text-indigo-800" },
  CANCELLED: { label: N_("Cancelled"), tone: "bg-slate-200 text-slate-700" },
  CLOSED: { label: N_("Completed"), tone: "bg-emerald-100 text-emerald-800" },
  SUBMITTED: { label: N_("Offer sent"), tone: "bg-sky-100 text-sky-800" },
  WITHDRAWN: { label: N_("Withdrawn"), tone: "bg-slate-200 text-slate-700" },
  ACCEPTED: { label: N_("Accepted"), tone: "bg-emerald-100 text-emerald-800" },
  NOT_SELECTED: { label: N_("Not selected"), tone: "bg-slate-200 text-slate-700" },
  CONFIRMED: { label: N_("Booked"), tone: "bg-indigo-100 text-indigo-800" },
  IN_REPAIR: { label: N_("In repair"), tone: "bg-amber-100 text-amber-900" },
  AWAITING_CONFIRMATION: { label: N_("Done – waiting for customer"), tone: "bg-violet-100 text-violet-800" },
  DISPUTED: { label: N_("Under review"), tone: "bg-red-100 text-red-800" },
  COMPLETED: { label: N_("Completed"), tone: "bg-emerald-100 text-emerald-800" },
  PENDING: { label: N_("Waiting for answer"), tone: "bg-amber-100 text-amber-900" },
  APPROVED: { label: N_("Approved"), tone: "bg-emerald-100 text-emerald-800" },
  REJECTED: { label: N_("Rejected"), tone: "bg-slate-200 text-slate-700" },
  OPEN_DISPUTE: { label: N_("Open"), tone: "bg-red-100 text-red-800" },
};

/** Status as text (never colour alone). */
export function StatusBadge({ status, label }: { status: AnyStatus; label?: string }) {
  const { t } = useTranslation();
  const s = STATUS[status];
  return (
    <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold", s.tone)}>
      {label ?? t(s.label)}
    </span>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-slate-600">{children}</p>;
}

/** A labelled textarea with an announced error. */
export function TextAreaField({
  label,
  hint,
  error,
  ...props
}: { label: string; hint?: string; error?: string | null } & ComponentProps<"textarea">) {
  const id = useId();
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Textarea
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
        {...props}
      />
      {hint && !error ? (
        <p id={`${id}-hint`} className="text-xs text-slate-500">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
    </div>
  );
}

/** A labelled native select (keyboard and screen-reader friendly by default). */
export function SelectField({
  label,
  error,
  children,
  className,
  ...props
}: { label: string; error?: string | null } & ComponentProps<"select">) {
  const id = useId();
  return (
    <div className={cn("grid gap-1.5", className)}>
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        className="h-10 rounded-lg border border-input bg-white px-3 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        {...props}
      >
        {children}
      </select>
      {error ? (
        <p id={`${id}-error`} className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function Detail({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="grid gap-0.5">
      <dt className="text-xs font-medium tracking-wide text-slate-500 uppercase">{term}</dt>
      <dd className="text-slate-900">{children}</dd>
    </div>
  );
}

/** "Mon 14 Dec, 10:00" in Baku time. */
export function formatDateTime(iso: string): string {
  return bakuFormat({ weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}

export function formatHours(hours: number): string {
  const days = hours / 24;
  if (hours < 24 || !Number.isInteger(days)) return i18n.t("{{count}} h", { count: hours });
  return i18n.t("{{count}} days", { count: days });
}
