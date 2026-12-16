import { useState } from "react";
import type { ComponentProps, FormEvent } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Link, Navigate, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { N_ } from "@/i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { User } from "@/features/accounts/api";
import { FormError, FormField } from "@/features/accounts/FormField";
import { garagesApi } from "@/features/garages/api";
import type { Membership } from "@/features/garages/api";
import { formatDate, formatDistance, localName } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toaster";

import { garageWorkApi } from "./api";
import type { Booking, GarageRepairRequest, ItemKind, PriceType, Quotation, RequestStatus } from "./api";
import { AcceptedOffer, BookingSummary, DisputeCard, ProposalCard, Timeline } from "./BookingDetails";
import { describeRepairError } from "./errors";
import { QuoteCard } from "./RequestDetailPage";
import { ReceivedReview } from "./ReviewCard";
import { Amount, Card, Detail, Empty, Loaded, Page, SelectField, StatusBadge, TextAreaField } from "./ui";

/** /garage: the garage staff's workspace. Staff of several garages pick one. */
export function GarageHomePage({ user }: { user: User }) {
  const { t } = useTranslation();
  const garages = useResource(`my-garages:${user.id}`, (signal) => garagesApi.myGarages({ signal }));
  if (user.role !== "GARAGE_STAFF") return <Navigate to="/requests" replace />;
  return (
    <Loaded resource={garages}>
      {(list) =>
        list.length === 1 && list[0] ? (
          <Navigate to={`/garage/${list[0].garage_id}`} replace />
        ) : (
          <Page title={t("Garage workspace")} intro={t("Choose a garage.")}>
            {list.length === 0 ? (
              <Empty>{t("Your account is not linked to a garage yet.")}</Empty>
            ) : (
              <ul className="grid gap-3">
                {list.map((m: Membership) => (
                  <li key={m.garage_id}>
                    <Link
                      to={`/garage/${m.garage_id}`}
                      className="block rounded-2xl border border-slate-200 bg-white p-5 font-semibold hover:border-sky-300"
                    >
                      {m.name}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Page>
        )
      }
    </Loaded>
  );
}

const FEED_FILTERS: { value: RequestStatus | ""; label: string }[] = [
  { value: "OPEN", label: N_("Open requests") },
  { value: "", label: N_("All") },
  { value: "BOOKED", label: N_("Booked") },
  { value: "CLOSED", label: N_("Completed") },
  { value: "CANCELLED", label: N_("Cancelled") },
];

/** /garage/:garageId: requests sent to this garage and its bookings. */
export function GarageDashboardPage() {
  const { t } = useTranslation();
  const { garageId = "" } = useParams();
  const [tab, setTab] = useState<"requests" | "offers" | "bookings">("requests");
  const [filter, setFilter] = useState<RequestStatus | "">("OPEN");

  return (
    <Page
      title={t("Garage workspace")}
      intro={t("Requests customers sent to your garage, your offers and your bookings.")}
      actions={
        <Button asChild variant="outline">
          <Link to={`/garage/${garageId}/profile`}>{t("Garage profile")}</Link>
        </Button>
      }
    >
      <div role="tablist" aria-label={t("Workspace")} className="flex gap-2">
        {(["requests", "offers", "bookings"] as const).map((name) => (
          <Button
            key={name}
            role="tab"
            aria-selected={tab === name}
            variant={tab === name ? "default" : "outline"}
            onClick={() => setTab(name)}
          >
            {t(TAB_LABEL[name])}
          </Button>
        ))}
      </div>
      {tab === "requests" ? (
        <>
          <SelectField
            label={t("Show")}
            className="w-52"
            value={filter}
            onChange={(e) => setFilter(e.target.value as RequestStatus | "")}
          >
            {FEED_FILTERS.map((f) => (
              <option key={f.value} value={f.value}>
                {t(f.label)}
              </option>
            ))}
          </SelectField>
          <RequestFeed garageId={garageId} status={filter || null} />
        </>
      ) : tab === "offers" ? (
        <GarageOffers garageId={garageId} />
      ) : (
        <GarageBookings garageId={garageId} />
      )}
    </Page>
  );
}

function RequestFeed({ garageId, status }: { garageId: string; status: RequestStatus | null }) {
  const { t } = useTranslation();
  const list = usePagedList<GarageRepairRequest>(`feed:${garageId}:${status ?? "all"}`, (offset, signal) =>
    garageWorkApi.feed(garageId, offset, status, { signal }),
  );
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{t("No requests here yet.")}</Empty>;
  return (
    <>
      <ul className="grid gap-3">
        {list.items.map((r) => (
          <li key={r.id}>
            <Link
              to={`/garage/${garageId}/requests/${r.id}`}
              className="block rounded-2xl border border-slate-200 bg-white p-5 hover:border-sky-300"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-semibold">{r.title}</h2>
                <span className="flex gap-2">
                  {r.my_quotation ? <StatusBadge status={r.my_quotation.status} /> : null}
                  <StatusBadge status={r.status} />
                </span>
              </div>
              <p className="mt-1 text-sm text-slate-600">
                {r.category ? localName(r.category) : t("Repair")} ·{" "}
                {r.vehicle ? `${r.vehicle.make} ${r.vehicle.model} (${r.vehicle.year})` : t("Car")} · {r.district}
                {r.distance_km != null ? ` · ${formatDistance(r.distance_km)} away` : ""} · {formatDate(r.created_at)}
              </p>
            </Link>
          </li>
        ))}
      </ul>
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {t("Show more")}
        </Button>
      ) : null}
    </>
  );
}

const TAB_LABEL = { requests: N_("Requests"), offers: N_("My offers"), bookings: N_("Bookings") } as const;

function GarageOffers({ garageId }: { garageId: string }) {
  const { t } = useTranslation();
  const list = usePagedList<Quotation>(`garage-offers:${garageId}`, (offset, signal) =>
    garageWorkApi.quotations(garageId, offset, { signal }),
  );
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{t("You have not sent any offers yet.")}</Empty>;
  return (
    <>
      <ul className="grid gap-3">
        {list.items.map((q) => (
          <li key={q.id}>
            <Link
              to={`/garage/${garageId}/requests/${q.repair_request_id}`}
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white p-5 hover:border-sky-300"
            >
              <span>
                <span className="block font-semibold">{q.request_title ?? t("Repair request")}</span>
                <span className="text-sm text-slate-600">
                  <Amount money={q.total} /> · {q.price_type === "ESTIMATE" ? t("Estimate") : t("Confirmed price")} ·{" "}
                  {t("sent {{date}}", { date: formatDate(q.created_at) })}
                </span>
              </span>
              <StatusBadge status={q.status} />
            </Link>
          </li>
        ))}
      </ul>
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {t("Show more")}
        </Button>
      ) : null}
    </>
  );
}

function GarageBookings({ garageId }: { garageId: string }) {
  const { t } = useTranslation();
  const list = usePagedList<Booking>(`garage-bookings:${garageId}`, (offset, signal) =>
    garageWorkApi.bookings(garageId, offset, { signal }),
  );
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{t("No bookings yet.")}</Empty>;
  return (
    <ul className="grid gap-3">
      {list.items.map((b) => (
        <li key={b.id}>
          <Link
            to={`/garage/${garageId}/bookings/${b.id}`}
            className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white p-5 hover:border-sky-300"
          >
            <span>
              <span className="block font-semibold">{b.request.title}</span>
              <span className="text-sm text-slate-600">
                {b.customer_name} · {t("booked {{date}}", { date: formatDate(b.created_at) })}
              </span>
            </span>
            <StatusBadge status={b.status} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** /garage/:garageId/requests/:requestId: one request, and this garage's offer. */
export function GarageRequestPage() {
  const { t } = useTranslation();
  const { garageId = "", requestId = "" } = useParams();
  const request = useResource(`garage-request:${garageId}:${requestId}`, (signal) =>
    garageWorkApi.request(garageId, requestId, { signal }),
  );
  const toast = useToast();
  const [withdrawing, setWithdrawing] = useState(false);

  return (
    <Loaded resource={request}>
      {(r) => {
        const mine = r.my_quotation;
        async function withdraw() {
          if (!mine) return;
          setWithdrawing(true);
          try {
            await garageWorkApi.withdraw(garageId, mine.id);
            toast({ title: t("Offer withdrawn") });
            request.reload();
          } catch (err) {
            toast({ title: describeRepairError(err), tone: "error" });
          } finally {
            setWithdrawing(false);
          }
        }
        return (
          <Page
            title={r.title}
            intro={<StatusBadge status={r.status} />}
            back={{ to: `/garage/${garageId}`, label: t("Workspace") }}
          >
            <Card title={t("Request")}>
              <dl className="grid gap-4 sm:grid-cols-2">
                <Detail term={t("Customer")}>{r.customer_name}</Detail>
                <Detail term={t("Car")}>
                  {r.vehicle ? `${r.vehicle.make} ${r.vehicle.model} (${r.vehicle.year})` : "—"}
                </Detail>
                <Detail term={t("Service")}>{r.category ? localName(r.category) : "—"}</Detail>
                <Detail term={t("Area")}>
                  {r.district}
                  {r.distance_km != null ? ` · ${t("about {{distance}} from you", { distance: formatDistance(r.distance_km) })}` : ""}
                </Detail>
                <div className="sm:col-span-2">
                  <Detail term={t("Problem")}>
                    <span className="whitespace-pre-line">{r.symptoms}</span>
                  </Detail>
                </div>
              </dl>
              <p className="mt-3 text-xs text-slate-500">{t("The exact address is shared only once the customer books you.")}</p>
            </Card>
            {mine && mine.status !== "WITHDRAWN" ? (
              <Card title={t("Your offer")}>
                <QuoteCard quote={mine} />
                {mine.status === "SUBMITTED" ? (
                  <Button variant="outline" className="mt-3" onClick={() => void withdraw()} disabled={withdrawing}>
                    {withdrawing ? t("Withdrawing…") : t("Withdraw offer")}
                  </Button>
                ) : null}
              </Card>
            ) : r.status === "OPEN" ? (
              <QuoteForm garageId={garageId} requestId={r.id} onSent={request.reload} />
            ) : (
              <Empty>{t("This request no longer takes offers.")}</Empty>
            )}
          </Page>
        );
      }}
    </Loaded>
  );
}

type Line = { key: number; kind: ItemKind; description: string; quantity: string; unit_price: string };

let lineKey = 1;
const newLine = (kind: ItemKind): Line => ({ key: lineKey++, kind, description: "", quantity: "1", unit_price: "" });

const PRICE = /^\d{1,7}(\.\d{1,2})?$/;
const QTY = /^\d{1,4}(\.\d{1,2})?$/;

/** Sum of lines in qəpik using integer maths: a preview only; the server computes the real total. */
export function previewTotal(lines: { quantity: string; unit_price: string }[]): string | null {
  let total = 0n;
  for (const line of lines) {
    if (!PRICE.test(line.unit_price) || !QTY.test(line.quantity)) return null;
    const cents = (s: string) => {
      const [w = "0", f = ""] = s.split(".");
      return BigInt(w) * 100n + BigInt((f + "00").slice(0, 2));
    };
    // quantity (×100) × price (×100) / 100, rounded half up
    total += (cents(line.quantity) * cents(line.unit_price) + 50n) / 100n;
  }
  const whole = total / 100n;
  const frac = (total % 100n).toString().padStart(2, "0");
  return `${whole}.${frac}`;
}

function QuoteForm({ garageId, requestId, onSent }: { garageId: string; requestId: string; onSent: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [lines, setLines] = useState<Line[]>([newLine("LABOR")]);
  const [priceType, setPriceType] = useState<PriceType>("ESTIMATE");
  const [hours, setHours] = useState("");
  const [notes, setNotes] = useState("");
  const [slots, setSlots] = useState<string[]>([""]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const update = (key: number, change: Partial<Line>) =>
    setLines((all) => all.map((l) => (l.key === key ? { ...l, ...change } : l)));

  const preview = previewTotal(lines);
  const valid =
    lines.length > 0 &&
    lines.every((l) => l.description.trim() && PRICE.test(l.unit_price) && QTY.test(l.quantity) && Number(l.quantity) > 0) &&
    /^\d+$/.test(hours) &&
    Number(hours) >= 1;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid || pending) return;
    setPending(true);
    setError(null);
    try {
      await garageWorkApi.quote(garageId, requestId, {
        price_type: priceType,
        items: lines.map(({ kind, description, quantity, unit_price }) => ({ kind, description, quantity, unit_price })),
        estimated_duration_hours: Number(hours),
        notes: notes.trim() || null,
        // datetime-local is the user's wall clock; Baku is UTC+4 all year.
        appointment_options: slots.filter(Boolean).map((s) => `${s}:00+04:00`),
      });
      toast({ title: t("Offer sent"), description: t("The customer can now compare it.") });
      onSent();
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Card title={t("Send an offer")}>
      <form onSubmit={(e) => void submit(e)} className="grid gap-5" noValidate>
        <fieldset className="grid gap-3">
          <legend className="mb-2 font-medium">{t("Itemized price (AZN)")}</legend>
          {lines.map((line, i) => (
            <div key={line.key} className="grid gap-2 rounded-xl border border-slate-200 p-3 sm:grid-cols-[8rem_1fr_5rem_7rem_auto] sm:items-end">
              <SelectField
                label={t("Type")}
                value={line.kind}
                onChange={(e) => update(line.key, { kind: e.target.value as ItemKind })}
              >
                <option value="LABOR">{t("Labor")}</option>
                <option value="PART">{t("Part")}</option>
                <option value="DIAGNOSTIC">{t("Diagnostic")}</option>
              </SelectField>
              <LineInput label={t("Description")} value={line.description} maxLength={255} onChange={(v) => update(line.key, { description: v })} />
              <LineInput label={t("Qty")} inputMode="decimal" value={line.quantity} onChange={(v) => update(line.key, { quantity: v })} />
              <LineInput label={t("Unit price")} inputMode="decimal" placeholder="0.00" value={line.unit_price} onChange={(v) => update(line.key, { unit_price: v })} />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={t("Remove line {{number}}", { number: i + 1 })}
                disabled={lines.length === 1}
                onClick={() => setLines((all) => all.filter((l) => l.key !== line.key))}
              >
                <Trash2 />
              </Button>
            </div>
          ))}
          <div>
            <Button type="button" variant="outline" onClick={() => setLines((all) => [...all, newLine("PART")])} disabled={lines.length >= 50}>
              <Plus aria-hidden="true" /> {t("Add line")}
            </Button>
          </div>
          <p className="text-sm text-slate-700" aria-live="polite">
            {t("Estimated total: {{amount}}", { amount: preview ? `${preview} AZN` : "—" })}{" "}
            <span className="text-slate-500">{t("(the saved total is calculated by Mufta.az)")}</span>
          </p>
        </fieldset>

        <fieldset className="grid gap-2">
          <legend className="mb-1 font-medium">{t("Price type")}</legend>
          <label className="flex items-center gap-2">
            <input type="radio" name="price_type" checked={priceType === "ESTIMATE"} onChange={() => setPriceType("ESTIMATE")} />
            {t("Estimate – may change after inspection")}
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" name="price_type" checked={priceType === "CONFIRMED"} onChange={() => setPriceType("CONFIRMED")} />
            {t("Confirmed price")}
          </label>
        </fieldset>

        <FormField
          label={t("Estimated duration (hours)")}
          inputMode="numeric"
          value={hours}
          onChange={(e) => setHours(e.target.value.replace(/\D/g, "").slice(0, 4))}
        />

        <fieldset className="grid gap-2">
          <legend className="mb-1 font-medium">{t("Start times you can offer (optional, up to 3, Baku time)")}</legend>
          {slots.map((slot, i) => (
            <Input
              key={i}
              type="datetime-local"
              aria-label={t("Start time {{number}}", { number: i + 1 })}
              className="h-10 max-w-xs"
              value={slot}
              onChange={(e) => setSlots((all) => all.map((s, j) => (j === i ? e.target.value : s)))}
            />
          ))}
          {slots.length < 3 ? (
            <div>
              <Button type="button" variant="ghost" onClick={() => setSlots((all) => [...all, ""])}>
                {t("Add another time")}
              </Button>
            </div>
          ) : null}
        </fieldset>

        <TextAreaField label={t("Notes for the customer (optional)")} rows={3} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
        <FormError message={error} />
        <div>
          <Button type="submit" size="lg" className="h-10 px-5" disabled={!valid || pending}>
            {pending ? t("Sending…") : t("Send offer")}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function LineInput({
  label,
  value,
  onChange,
  ...rest
}: { label: string; value: string; onChange: (v: string) => void } & Omit<ComponentProps<"input">, "onChange" | "value">) {
  return (
    <label className="grid gap-1.5 text-sm font-medium">
      {label}
      <Input className="h-10 font-normal" value={value} onChange={(e) => onChange(e.target.value)} {...rest} />
    </label>
  );
}

/** /garage/:garageId/bookings/:bookingId: move the repair forward, post progress, propose extra work. */
export function GarageBookingPage() {
  const { t } = useTranslation();
  const { garageId = "", bookingId = "" } = useParams();
  const booking = useResource(`garage-booking:${garageId}:${bookingId}`, (signal) =>
    garageWorkApi.booking(garageId, bookingId, { signal }),
  );
  return (
    <Loaded resource={booking}>
      {(b) => (
        <Page title={b.request.title} intro={t("Booking for {{name}}", { name: b.customer_name })} back={{ to: `/garage/${garageId}`, label: t("Workspace") }}>
          <GarageActions garageId={garageId} booking={b} onChange={booking.set} />
          <ReceivedReview booking={b} />
          <DisputeCard booking={b} />
          <BookingSummary booking={b} audience="garage" />
          <Timeline booking={b} />
          {b.proposals.length > 0 ? (
            <Card title={t("Extra-work proposals")}>
              <div className="grid gap-3">
                {b.proposals.map((p) => (
                  <ProposalCard
                    key={p.id}
                    proposal={p}
                    actions={
                      p.status === "PENDING" ? (
                        <WithdrawProposal garageId={garageId} bookingId={b.id} proposalId={p.id} onChange={booking.set} />
                      ) : undefined
                    }
                  />
                ))}
              </div>
            </Card>
          ) : null}
          <AcceptedOffer booking={b} />
        </Page>
      )}
    </Loaded>
  );
}

function WithdrawProposal({
  garageId,
  bookingId,
  proposalId,
  onChange,
}: {
  garageId: string;
  bookingId: string;
  proposalId: string;
  onChange: (b: Booking) => void;
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  return (
    <Button
      variant="outline"
      className="mt-3"
      disabled={busy}
      onClick={() => {
        setBusy(true);
        garageWorkApi
          .withdrawProposal(garageId, bookingId, proposalId)
          .then((b) => {
            onChange(b);
            toast({ title: t("Proposal withdrawn") });
          })
          .catch((err: unknown) => toast({ title: describeRepairError(err), tone: "error" }))
          .finally(() => setBusy(false));
      }}
    >
      {t("Withdraw proposal")}
    </Button>
  );
}

function GarageActions({ garageId, booking, onChange }: { garageId: string; booking: Booking; onChange: (b: Booking) => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [proposing, setProposing] = useState(false);

  async function run(action: () => Promise<Booking>, done: string) {
    setBusy(true);
    setError(null);
    try {
      onChange(await action());
      toast({ title: done });
      return true;
    } catch (err) {
      setError(describeRepairError(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  const status = booking.status;
  if (status === "COMPLETED") {
    return <Card title={t("Repair completed")}>{t("This booking is closed.")}</Card>;
  }

  return (
    <Card title={t("Next step")} tone="attention">
      {status === "CONFIRMED" ? (
        <Button disabled={busy} onClick={() => void run(() => garageWorkApi.setStatus(garageId, booking.id, "IN_REPAIR"), t("Repair started"))}>
          {t("Start repair")}
        </Button>
      ) : null}
      {status === "IN_REPAIR" ? (
        <div className="flex flex-wrap gap-2">
          <Button
            disabled={busy || booking.has_pending_proposal}
            onClick={() => void run(() => garageWorkApi.setStatus(garageId, booking.id, "AWAITING_CONFIRMATION"), t("Marked as done"))}
          >
            {t("Mark repair done")}
          </Button>
          <Button variant="outline" disabled={busy || booking.has_pending_proposal} onClick={() => setProposing(true)}>
            {t("Propose extra work")}
          </Button>
        </div>
      ) : null}
      {status === "IN_REPAIR" && booking.has_pending_proposal ? (
        <p className="mt-2 text-sm text-amber-900">{t("Waiting for the customer to answer your extra-work proposal.")}</p>
      ) : null}
      {status === "AWAITING_CONFIRMATION" ? (
        <p>{t("Waiting for the customer to confirm the repair is done.")}</p>
      ) : null}
      {status === "DISPUTED" ? <p>{t("The customer reported a problem. A Mufta.az admin is reviewing it.")}</p> : null}

      {status === "CONFIRMED" || status === "IN_REPAIR" ? (
        <form
          className="mt-5 grid gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void run(() => garageWorkApi.progress(garageId, booking.id, message), t("Update posted")).then((ok) => {
              if (ok) setMessage("");
            });
          }}
        >
          <TextAreaField
            label={t("Progress update for the customer")}
            rows={3}
            maxLength={2000}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
          />
          <div>
            <Button type="submit" variant="outline" disabled={busy || !message.trim()}>
              {t("Post update")}
            </Button>
          </div>
        </form>
      ) : null}
      <div className="mt-3">
        <FormError message={error} />
      </div>
      {proposing ? (
        <ProposalDialog
          onClose={() => setProposing(false)}
          onSubmit={async (input) => {
            const ok = await run(() => garageWorkApi.propose(garageId, booking.id, input), t("Proposal sent to the customer"));
            if (ok) setProposing(false);
          }}
          busy={busy}
          error={error}
        />
      ) : null}
    </Card>
  );
}

function ProposalDialog({
  onClose,
  onSubmit,
  busy,
  error,
}: {
  onClose: () => void;
  onSubmit: (input: { reason: string; items: { kind: "LABOR" | "PART"; description: string; quantity: string; unit_price: string }[] }) => Promise<void>;
  busy: boolean;
  error: string | null;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const [lines, setLines] = useState<Line[]>([newLine("PART")]);
  const update = (key: number, change: Partial<Line>) =>
    setLines((all) => all.map((l) => (l.key === key ? { ...l, ...change } : l)));
  const preview = previewTotal(lines);
  const valid =
    reason.trim().length >= 10 &&
    lines.every((l) => l.description.trim() && PRICE.test(l.unit_price) && QTY.test(l.quantity) && Number(l.quantity) > 0);

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent className="max-w-2xl">
        <DialogTitle>{t("Propose extra work")}</DialogTitle>
        <DialogDescription>{t("The customer must approve before you do this work.")}</DialogDescription>
        <TextAreaField label={t("Why is it needed")} hint={t("At least 10 characters.")} rows={3} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} />
        {lines.map((line, i) => (
          <div key={line.key} className="grid gap-2 sm:grid-cols-[7rem_1fr_4.5rem_6.5rem_auto] sm:items-end">
            <SelectField label={t("Type")} value={line.kind} onChange={(e) => update(line.key, { kind: e.target.value as ItemKind })}>
              <option value="LABOR">{t("Labor")}</option>
              <option value="PART">{t("Part")}</option>
            </SelectField>
            <LineInput label={t("Description")} value={line.description} maxLength={255} onChange={(v) => update(line.key, { description: v })} />
            <LineInput label={t("Qty")} inputMode="decimal" value={line.quantity} onChange={(v) => update(line.key, { quantity: v })} />
            <LineInput label={t("Unit price")} inputMode="decimal" value={line.unit_price} onChange={(v) => update(line.key, { unit_price: v })} />
            <Button type="button" variant="ghost" size="icon" aria-label={t("Remove line {{number}}", { number: i + 1 })} disabled={lines.length === 1} onClick={() => setLines((all) => all.filter((l) => l.key !== line.key))}>
              <Trash2 />
            </Button>
          </div>
        ))}
        <div>
          <Button type="button" variant="outline" onClick={() => setLines((all) => [...all, newLine("LABOR")])}>
            <Plus aria-hidden="true" /> {t("Add line")}
          </Button>
        </div>
        <p className="text-sm">{t("Estimated extra: {{amount}}", { amount: preview ? `${preview} AZN` : "—" })}</p>
        <FormError message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            {t("Cancel")}
          </Button>
          <Button
            disabled={!valid || busy}
            onClick={() =>
              void onSubmit({
                reason,
                items: lines.map((l) => ({ kind: l.kind === "DIAGNOSTIC" ? "LABOR" : l.kind, description: l.description, quantity: l.quantity, unit_price: l.unit_price })),
              })
            }
          >
            {busy ? t("Sending…") : t("Send to customer")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
