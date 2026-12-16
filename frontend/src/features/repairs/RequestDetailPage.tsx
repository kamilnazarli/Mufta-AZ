import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { N_ } from "@/i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { FormError, FormField } from "@/features/accounts/FormField";
import { formatDate, formatDistance, formatRating, localName } from "@/features/garages/format";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toaster";

import { bookingsApi, requestsApi } from "./api";
import type { Quotation, QuoteSort, RepairRequest, RepairRequestChanges } from "./api";
import { describeRepairError } from "./errors";
import { Amount, Card, Detail, Empty, formatDateTime, formatHours, Loaded, Page, SelectField, StatusBadge, TextAreaField } from "./ui";

/** /requests/:id: the customer's request, its offers side by side, accept one. */
export function RequestDetailPage() {
  const { requestId = "" } = useParams();
  const request = useResource(`request:${requestId}`, (signal) => requestsApi.get(requestId, { signal }));

  return (
    <Loaded resource={request}>
      {(data) => <RequestView request={data} onChange={request.set} />}
    </Loaded>
  );
}

function RequestView({ request, onChange }: { request: RepairRequest; onChange: (r: RepairRequest) => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [cancelling, setCancelling] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function cancel() {
    setCancelling(true);
    setError(null);
    try {
      onChange(await requestsApi.cancel(request.id));
      setConfirmCancel(false);
      toast({ title: t("Request cancelled") });
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setCancelling(false);
    }
  }

  return (
    <Page
      title={request.title}
      intro={
        <span className="flex flex-wrap items-center gap-2">
          <StatusBadge status={request.status} /> {t("Sent {{date}}", { date: formatDate(request.created_at) })}
        </span>
      }
      back={{ to: "/requests", label: t("My Requests") }}
      actions={
        request.status === "OPEN" ? (
          <>
            {/* Editable only until a garage sends an offer; the server also refuses after a withdrawn one. */}
            {request.live_quote_count === 0 ? (
              <Button variant="outline" onClick={() => setEditing(true)}>
                {t("Edit")}
              </Button>
            ) : null}
            <Button variant="outline" onClick={() => setConfirmCancel(true)}>
              {t("Cancel request")}
            </Button>
          </>
        ) : null
      }
    >
      {request.status !== "OPEN" && request.status !== "CANCELLED" ? <BookingLink requestId={request.id} /> : null}

      <Card title={t("Request")}>
        <dl className="grid gap-4 sm:grid-cols-2">
          <Detail term={t("Car")}>
            {request.vehicle
              ? `${request.vehicle.make} ${request.vehicle.model} (${request.vehicle.year})`
              : "—"}
          </Detail>
          <Detail term={t("Service")}>{request.category ? localName(request.category) : "—"}</Detail>
          <Detail term={t("District")}>{request.district}</Detail>
          <Detail term={t("Exact address")}>{request.address_details ?? t("Not given")}</Detail>
          <div className="sm:col-span-2">
            <Detail term={t("Problem")}>
              <span className="whitespace-pre-line">{request.symptoms}</span>
            </Detail>
          </div>
          <div className="sm:col-span-2">
            <Detail term={t("Sent to")}>{request.recipients.map((g) => g.name).join(", ") || "—"}</Detail>
          </div>
        </dl>
      </Card>

      {request.status === "CANCELLED" ? null : <Offers request={request} />}

      {editing ? (
        <EditRequestDialog
          request={request}
          onClose={() => setEditing(false)}
          onSaved={(updated) => {
            onChange(updated);
            setEditing(false);
          }}
        />
      ) : null}

      <Dialog open={confirmCancel} onOpenChange={setConfirmCancel}>
        <DialogContent>
          <DialogTitle>{t("Cancel this request?")}</DialogTitle>
          <DialogDescription>
            {t("Garages can no longer send offers, and offers already sent are closed. This cannot be undone.")}
          </DialogDescription>
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setConfirmCancel(false)}>
              {t("Keep request")}
            </Button>
            <Button variant="destructive" onClick={() => void cancel()} disabled={cancelling}>
              {cancelling ? t("Cancelling…") : t("Cancel request")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Page>
  );
}

export function requestChanges(
  request: RepairRequest,
  draft: { title: string; symptoms: string; address: string },
): RepairRequestChanges {
  const changes: RepairRequestChanges = {};
  const title = draft.title.trim();
  const symptoms = draft.symptoms.trim();
  const address = draft.address.trim() || null;
  if (title !== request.title) changes.title = title;
  if (symptoms !== request.symptoms) changes.symptoms = symptoms;
  if (address !== request.address_details) changes.address_details = address;
  return changes;
}

function EditRequestDialog({
  request,
  onClose,
  onSaved,
}: {
  request: RepairRequest;
  onClose: () => void;
  onSaved: (request: RepairRequest) => void;
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const [draft, setDraft] = useState({
    title: request.title,
    symptoms: request.symptoms,
    address: request.address_details ?? "",
  });
  const [touched, setTouched] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const issues = {
    title: draft.title.trim().length < 3 ? t("Use at least 3 characters.") : null,
    symptoms: draft.symptoms.trim().length < 10 ? t("Describe the problem in at least 10 characters.") : null,
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (issues.title || issues.symptoms || pending) return;
    const changes = requestChanges(request, draft);
    if (Object.keys(changes).length === 0) return onClose();
    setPending(true);
    setError(null);
    try {
      onSaved(await requestsApi.update(request.id, changes));
      toast({ title: t("Request updated") });
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent className="max-w-xl">
        <DialogTitle>{t("Edit request")}</DialogTitle>
        <DialogDescription>
          {t("You can change the text until a garage sends an offer. The car, service, location and garages stay the same.")}
        </DialogDescription>
        <form onSubmit={(e) => void submit(e)} className="grid gap-4" noValidate>
          <FormField
            label={t("Title")}
            value={draft.title}
            maxLength={120}
            error={touched ? issues.title : null}
            onChange={(e) => setDraft((d) => ({ ...d, title: e.target.value }))}
          />
          <TextAreaField
            label={t("Problem")}
            rows={5}
            value={draft.symptoms}
            maxLength={4000}
            error={touched ? issues.symptoms : null}
            onChange={(e) => setDraft((d) => ({ ...d, symptoms: e.target.value }))}
          />
          <FormField
            label={t("Exact address (optional)")}
            hint={t("Shown only to the garage you book.")}
            value={draft.address}
            maxLength={500}
            onChange={(e) => setDraft((d) => ({ ...d, address: e.target.value }))}
          />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              {t("Cancel")}
            </Button>
            <Button type="submit" disabled={pending}>
              {pending ? t("Saving…") : t("Save changes")}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function BookingLink({ requestId }: { requestId: string }) {
  const { t } = useTranslation();
  const booking = useResource(`booking-for:${requestId}`, (signal) => bookingsApi.forRequest(requestId, { signal }));
  if (booking.status !== "ready" || !booking.data) return null;
  return (
    <Card tone="attention">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p>
          <span className="font-semibold">
            {booking.data.garage ? t("Booked with {{name}}.", { name: booking.data.garage.name }) : t("Booked with the garage.")}
          </span>{" "}
          <StatusBadge status={booking.data.status} />
        </p>
        <Button asChild>
          <Link to={`/bookings/${booking.data.id}`}>{t("Follow the repair")}</Link>
        </Button>
      </div>
    </Card>
  );
}

const SORTS: { value: QuoteSort; label: string }[] = [
  { value: "price", label: N_("Lowest total") },
  { value: "duration", label: N_("Fastest") },
  { value: "distance", label: N_("Nearest") },
  { value: "rating", label: N_("Best rated") },
];

function Offers({ request }: { request: RepairRequest }) {
  const { t } = useTranslation();
  const [sort, setSort] = useState<QuoteSort>("price");
  const [accepting, setAccepting] = useState<Quotation | null>(null);
  const quotes = useResource(`quotes:${request.id}:${sort}:${request.status}`, (signal) =>
    requestsApi.quotations(request.id, sort, { signal }),
  );

  return (
    <Card
      title={
        <span className="flex flex-wrap items-center justify-between gap-3">
          {t("Offers")}
          <SelectField
            label={t("Sort offers")}
            className="w-44 text-sm font-normal"
            value={sort}
            onChange={(e) => setSort(e.target.value as QuoteSort)}
          >
            {SORTS.map((s) => (
              <option key={s.value} value={s.value}>
                {t(s.label)}
              </option>
            ))}
          </SelectField>
        </span>
      }
    >
      <Loaded resource={quotes}>
        {(list) =>
          list.length === 0 ? (
            <Empty>{t("No offers yet. Garages you chose can send one while the request is open.")}</Empty>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {list.map((quote) => (
                <QuoteCard
                  key={quote.id}
                  quote={quote}
                  canAccept={request.status === "OPEN" && quote.status === "SUBMITTED"}
                  onAccept={() => setAccepting(quote)}
                />
              ))}
            </div>
          )
        }
      </Loaded>
      {accepting ? (
        <AcceptDialog requestId={request.id} quote={accepting} onClose={() => setAccepting(null)} />
      ) : null}
    </Card>
  );
}

export function QuoteCard({
  quote,
  canAccept,
  onAccept,
}: {
  quote: Quotation;
  canAccept?: boolean;
  onAccept?: () => void;
}) {
  const { t } = useTranslation();
  const closed = quote.status !== "SUBMITTED" && quote.status !== "ACCEPTED";
  return (
    <article
      className={`rounded-xl border p-4 ${quote.status === "ACCEPTED" ? "border-emerald-400 bg-emerald-50/40" : "border-slate-200"} ${closed ? "opacity-70" : ""}`}
      aria-label={t("Offer from {{name}}", { name: quote.garage?.name ?? t("Garage") })}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">
            {quote.garage ? (
              <Link to={`/garages/${quote.garage.slug}`} className="hover:underline">
                {quote.garage.name}
              </Link>
            ) : (
              t("Garage")
            )}
          </h3>
          <p className="text-sm text-slate-600">
            {quote.garage?.rating.average != null
              ? `★ ${formatRating(quote.garage.rating.average)} (${quote.garage.rating.count})`
              : t("No reviews yet")}
            {quote.distance_km != null ? ` · ${formatDistance(quote.distance_km)}` : ""}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusBadge status={quote.status} />
          <span className="text-xs font-medium text-slate-600">
            {quote.price_type === "CONFIRMED" ? t("Confirmed price") : t("Estimate – may change after inspection")}
          </span>
        </div>
      </header>

      <table className="mt-3 w-full text-sm">
        <caption className="sr-only">{t("Itemized price")}</caption>
        <thead>
          <tr className="text-left text-xs text-slate-500">
            <th className="py-1 font-medium">{t("Item")}</th>
            <th className="py-1 text-right font-medium">{t("Qty")}</th>
            <th className="py-1 text-right font-medium">{t("Amount")}</th>
          </tr>
        </thead>
        <tbody>
          {quote.items.map((item, i) => (
            <tr key={i} className="border-t border-slate-100">
              <td className="py-1.5">
                <span className="mr-1 text-xs text-slate-500">{t(KIND_LABEL[item.kind])}</span>
                {item.description}
              </td>
              <td className="py-1.5 text-right tabular-nums">{trimQty(item.quantity)}</td>
              <td className="py-1.5 text-right">
                <Amount money={item.line_total} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <dl className="mt-3 grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-3 text-sm">
        <Detail term={t("Labor")}>
          <Amount money={quote.labor_total} />
        </Detail>
        <Detail term={t("Parts")}>
          <Amount money={quote.parts_total} />
        </Detail>
        <Detail term={t("Diagnostic")}>
          <Amount money={quote.diagnostic_total} />
        </Detail>
      </dl>
      <div className="mt-3 flex items-end justify-between gap-2">
        <div>
          <p className="text-xs text-slate-500">{t("Total")}</p>
          <Amount money={quote.total} className="text-2xl font-bold" />
        </div>
        <p className="text-sm text-slate-700">{t("Takes about {{duration}}", { duration: formatHours(quote.estimated_duration_hours) })}</p>
      </div>
      {quote.notes ? <p className="mt-3 text-sm whitespace-pre-line text-slate-700">{quote.notes}</p> : null}
      {quote.appointment_options.length > 0 ? (
        <p className="mt-2 text-sm text-slate-600">
          {t("Can start: {{times}}", { times: quote.appointment_options.map(formatDateTime).join(" · ") })}
        </p>
      ) : null}
      {canAccept && onAccept && quote.garage?.verification_status === "SUSPENDED" ? (
        <p className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          {t("This garage is suspended on Mufta.az, so this offer can no longer be accepted.")}
        </p>
      ) : canAccept && onAccept ? (
        <Button className="mt-4 w-full" onClick={onAccept}>
          {t("Accept this offer")}
        </Button>
      ) : null}
    </article>
  );
}

export const KIND_LABEL: Record<"LABOR" | "PART" | "DIAGNOSTIC", string> = {
  LABOR: N_("Labor"),
  PART: N_("Part"),
  DIAGNOSTIC: N_("Diagnostic"),
};

/** "1.00" -> "1", "1.50" -> "1.5". */
export function trimQty(quantity: string): string {
  return quantity.replace(/\.?0+$/, "");
}

function AcceptDialog({ requestId, quote, onClose }: { requestId: string; quote: Quotation; onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const toast = useToast();
  const [appointment, setAppointment] = useState<string>(quote.appointment_options[0] ?? "");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function accept() {
    setPending(true);
    setError(null);
    try {
      const booking = await requestsApi.accept(requestId, quote.id, appointment || null);
      toast({ title: t("Booked"), description: t("{{name}} has your booking.", { name: quote.garage?.name ?? t("The garage") }) });
      void navigate(`/bookings/${booking.id}`);
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent>
        <DialogTitle>{t("Accept the offer from {{name}}?", { name: quote.garage?.name ?? t("this garage") })}</DialogTitle>
        <DialogDescription>
          {t("This books the garage right away. The other offers are closed and you can no longer cancel the request.")}
        </DialogDescription>
        <dl className="grid grid-cols-2 gap-3 rounded-lg bg-slate-50 p-3">
          <Detail term={t("Total")}>
            <Amount money={quote.total} className="font-semibold" />
          </Detail>
          <Detail term={t("Price")}>{quote.price_type === "CONFIRMED" ? t("Confirmed") : t("Estimate")}</Detail>
          <Detail term={t("Takes about")}>{formatHours(quote.estimated_duration_hours)}</Detail>
        </dl>
        {quote.appointment_options.length > 0 ? (
          <fieldset className="grid gap-2">
            <legend className="mb-1 font-medium">{t("When should the garage start?")}</legend>
            {quote.appointment_options.map((option) => (
              <label key={option} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="appointment"
                  value={option}
                  checked={appointment === option}
                  onChange={() => setAppointment(option)}
                />
                {formatDateTime(option)}
              </label>
            ))}
          </fieldset>
        ) : (
          <p className="text-slate-600">{t("The garage did not offer start times.")}</p>
        )}
        <FormError message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            {t("Not now")}
          </Button>
          <Button onClick={() => void accept()} disabled={pending}>
            {pending ? t("Booking…") : t("Accept and book")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
