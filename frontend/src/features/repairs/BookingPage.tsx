import { useState } from "react";
import { Link, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { FormError } from "@/features/accounts/FormField";
import { formatDate, formatMoney } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toastContext";

import { bookingsApi } from "./api";
import type { Booking, Proposal } from "./api";
import { AcceptedOffer, BookingSummary, DisputeCard, ProposalCard, Timeline } from "./BookingDetails";
import { describeRepairError } from "./errors";
import { CustomerReview } from "./ReviewCard";
import { formatDateTime } from "./format";
import { Card, Empty, Loaded, Page, StatusBadge, TextAreaField } from "./ui";

/** /bookings: the customer's bookings. */
export function MyBookingsPage() {
  const { t } = useTranslation();
  const list = usePagedList<Booking>("my-bookings", (offset, signal) => bookingsApi.list(offset, { signal }));
  return (
    <Page title={t("My bookings")} intro={t("Repairs you booked, and where each one is.")} back={{ to: "/requests", label: t("My Requests") }}>
      {list.status === "loading" ? (
        <p role="status" className="text-slate-500">
          {t("Loading…")}
        </p>
      ) : list.status === "error" ? (
        <p role="alert" className="text-red-800">
          {describeRepairError(list.error)}
        </p>
      ) : list.items.length === 0 ? (
        <Empty>{t("No bookings yet. Accept an offer on one of your requests to book a garage.")}</Empty>
      ) : (
        <ul className="grid gap-3">
          {list.items.map((b) => (
            <li key={b.id}>
              <Link
                to={`/bookings/${b.id}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white p-5 hover:border-sky-300"
              >
                <span>
                  <span className="block font-semibold">{b.request.title}</span>
                  <span className="text-sm text-slate-600">
                    {b.garage?.name ?? t("Garage")} · {t("booked {{date}}", { date: formatDate(b.created_at) })}
                  </span>
                </span>
                <span className="flex items-center gap-3">
                  {b.has_pending_proposal ? <StatusBadge status="PENDING" label={t("Extra work to answer")} /> : null}
                  <StatusBadge status={b.status} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Page>
  );
}

/** /bookings/:id: follow the repair, answer extra work, confirm or report a problem. */
export function BookingPage() {
  const { bookingId = "" } = useParams();
  const booking = useResource(`booking:${bookingId}`, (signal) => bookingsApi.get(bookingId, { signal }));
  return (
    <Loaded resource={booking}>{(data) => <CustomerBooking booking={data} onChange={booking.set} />}</Loaded>
  );
}

function CustomerBooking({ booking, onChange }: { booking: Booking; onChange: (b: Booking) => void }) {
  const { t } = useTranslation();
  const pending = booking.proposals.filter((p) => p.status === "PENDING");
  const past = booking.proposals.filter((p) => p.status !== "PENDING");

  return (
    <Page
      title={booking.request.title}
      intro={booking.garage ? t("Booked with {{name}}", { name: booking.garage.name }) : t("Booked with the garage")}
      back={{ to: `/requests/${booking.request.id}`, label: t("Request") }}
    >
      {pending.map((p) => (
        <Card key={p.id} title={t("The garage asks to do extra work")} tone="attention">
          <p className="mb-3 text-sm text-slate-700">
            {t("The garage waits for your answer before doing this work. Nothing extra is added unless you approve.")}
          </p>
          <ProposalCard proposal={p} actions={<DecideProposal booking={booking} proposal={p} onChange={onChange} />} />
        </Card>
      ))}

      {booking.status === "AWAITING_CONFIRMATION" ? <ConfirmCompletion booking={booking} onChange={onChange} /> : null}
      <CustomerReview booking={booking} onChange={onChange} />
      <DisputeCard booking={booking} />
      <BookingSummary booking={booking} audience="customer" />
      <Timeline booking={booking} />
      {past.length > 0 ? (
        <Card title={t("Earlier extra-work proposals")}>
          <div className="grid gap-3">
            {past.map((p) => (
              <ProposalCard key={p.id} proposal={p} />
            ))}
          </div>
        </Card>
      ) : null}
      <AcceptedOffer booking={booking} />
    </Page>
  );
}

function DecideProposal({
  booking,
  proposal,
  onChange,
}: {
  booking: Booking;
  proposal: Proposal;
  onChange: (b: Booking) => void;
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const [choice, setChoice] = useState<"approve" | "reject" | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function decide() {
    if (!choice) return;
    setBusy(true);
    setError(null);
    try {
      onChange(await bookingsApi.decide(booking.id, proposal.id, choice === "approve", note.trim() || null));
      toast({ title: choice === "approve" ? t("Extra work approved") : t("Extra work rejected") });
      setChoice(null);
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => setChoice("approve")}>{t("Approve extra work")}</Button>
        <Button variant="outline" onClick={() => setChoice("reject")}>
          {t("Reject")}
        </Button>
      </div>
      <Dialog open={choice !== null} onOpenChange={(open) => (open ? null : setChoice(null))}>
        <DialogContent>
          <DialogTitle>{choice === "approve" ? t("Approve the extra work?") : t("Reject the extra work?")}</DialogTitle>
          <DialogDescription>
            {choice === "approve"
              ? t("The agreed total goes from {{total}} up by {{extra}}.", {
                  total: formatMoney(booking.agreed_price.total),
                  extra: formatMoney(proposal.total),
                })
              : t("The garage will not do this work. The agreed total stays the same.")}
          </DialogDescription>
          <TextAreaField
            label={t("Note to the garage (optional)")}
            rows={3}
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setChoice(null)}>
              {t("Back")}
            </Button>
            <Button variant={choice === "reject" ? "destructive" : "default"} onClick={() => void decide()} disabled={busy}>
              {busy ? t("Saving…") : choice === "approve" ? t("Approve") : t("Reject")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ConfirmCompletion({ booking, onChange }: { booking: Booking; onChange: (b: Booking) => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [mode, setMode] = useState<"confirm" | "dispute" | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      if (mode === "confirm") {
        onChange(await bookingsApi.confirm(booking.id));
        toast({ title: t("Repair completed"), description: t("Thank you for confirming.") });
      } else {
        onChange(await bookingsApi.dispute(booking.id, reason));
        toast({ title: t("Problem reported"), description: t("A Mufta.az admin will review it.") });
      }
      setMode(null);
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={t("The garage says the repair is done")} tone="attention">
      <p className="text-slate-700">
        {t("Check the car, then confirm. If something is still wrong, report it and a Mufta.az admin will decide.")}
        {booking.auto_confirm_at
          ? ` ${t("If you do nothing, the repair is marked completed on {{date}}.", { date: formatDateTime(booking.auto_confirm_at) })}`
          : ""}
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => setMode("confirm")}>{t("Confirm repair is done")}</Button>
        <Button variant="outline" onClick={() => setMode("dispute")}>
          {t("Report a problem")}
        </Button>
      </div>
      <Dialog open={mode !== null} onOpenChange={(open) => (open ? null : setMode(null))}>
        <DialogContent>
          <DialogTitle>{mode === "confirm" ? t("Confirm the repair is done?") : t("Report a problem")}</DialogTitle>
          <DialogDescription>
            {mode === "confirm"
              ? t("The booking is marked completed. This cannot be undone.")
              : t("Describe what is still wrong. A Mufta.az admin reviews it and decides whether the repair is complete or goes back to the garage.")}
          </DialogDescription>
          {mode === "dispute" ? (
            <TextAreaField
              label={t("What is still wrong")}
              hint={t("At least 10 characters.")}
              rows={4}
              maxLength={2000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          ) : null}
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setMode(null)}>
              {t("Back")}
            </Button>
            <Button
              onClick={() => void submit()}
              disabled={busy || (mode === "dispute" && reason.trim().length < 10)}
            >
              {busy ? t("Saving…") : mode === "confirm" ? t("Confirm") : t("Send report")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
