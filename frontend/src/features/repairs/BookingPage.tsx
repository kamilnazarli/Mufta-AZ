import { useState } from "react";
import { Link, useParams } from "react-router";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { FormError } from "@/features/accounts/FormField";
import { formatDate } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toaster";

import { bookingsApi } from "./api";
import type { Booking, Proposal } from "./api";
import { AcceptedOffer, BookingSummary, DisputeCard, ProposalCard, Timeline } from "./BookingDetails";
import { describeRepairError } from "./errors";
import { CustomerReview } from "./ReviewCard";
import { Amount, Card, Empty, formatDateTime, Loaded, Page, StatusBadge, TextAreaField } from "./ui";

/** /bookings: the customer's bookings. */
export function MyBookingsPage() {
  const list = usePagedList<Booking>("my-bookings", (offset, signal) => bookingsApi.list(offset, { signal }));
  return (
    <Page title="My bookings" intro="Repairs you booked, and where each one is." back={{ to: "/requests", label: "My Requests" }}>
      {list.status === "loading" ? (
        <p role="status" className="text-slate-500">
          Loading…
        </p>
      ) : list.status === "error" ? (
        <p role="alert" className="text-red-800">
          {describeRepairError(list.error)}
        </p>
      ) : list.items.length === 0 ? (
        <Empty>No bookings yet. Accept an offer on one of your requests to book a garage.</Empty>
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
                    {b.garage?.name ?? "Garage"} · booked {formatDate(b.created_at)}
                  </span>
                </span>
                <span className="flex items-center gap-3">
                  {b.has_pending_proposal ? <StatusBadge status="PENDING" label="Extra work to answer" /> : null}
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
  const pending = booking.proposals.filter((p) => p.status === "PENDING");
  const past = booking.proposals.filter((p) => p.status !== "PENDING");

  return (
    <Page
      title={booking.request.title}
      intro={`Booked with ${booking.garage?.name ?? "the garage"}`}
      back={{ to: `/requests/${booking.request.id}`, label: "Request" }}
    >
      {pending.map((p) => (
        <Card key={p.id} title="The garage asks to do extra work" tone="attention">
          <p className="mb-3 text-sm text-slate-700">
            The garage waits for your answer before doing this work. Nothing extra is added unless you approve.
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
        <Card title="Earlier extra-work proposals">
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
      toast({ title: choice === "approve" ? "Extra work approved" : "Extra work rejected" });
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
        <Button onClick={() => setChoice("approve")}>Approve extra work</Button>
        <Button variant="outline" onClick={() => setChoice("reject")}>
          Reject
        </Button>
      </div>
      <Dialog open={choice !== null} onOpenChange={(open) => (open ? null : setChoice(null))}>
        <DialogContent>
          <DialogTitle>{choice === "approve" ? "Approve the extra work?" : "Reject the extra work?"}</DialogTitle>
          <DialogDescription>
            {choice === "approve" ? (
              <>
                The agreed total goes from <Amount money={booking.agreed_price.total} /> up by{" "}
                <Amount money={proposal.total} className="font-semibold" />.
              </>
            ) : (
              "The garage will not do this work. The agreed total stays the same."
            )}
          </DialogDescription>
          <TextAreaField
            label="Note to the garage (optional)"
            rows={3}
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setChoice(null)}>
              Back
            </Button>
            <Button variant={choice === "reject" ? "destructive" : "default"} onClick={() => void decide()} disabled={busy}>
              {busy ? "Saving…" : choice === "approve" ? "Approve" : "Reject"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ConfirmCompletion({ booking, onChange }: { booking: Booking; onChange: (b: Booking) => void }) {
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
        toast({ title: "Repair completed", description: "Thank you for confirming." });
      } else {
        onChange(await bookingsApi.dispute(booking.id, reason));
        toast({ title: "Problem reported", description: "A Mufta.az admin will review it." });
      }
      setMode(null);
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="The garage says the repair is done" tone="attention">
      <p className="text-slate-700">
        Check the car, then confirm. If something is still wrong, report it and a Mufta.az admin will decide.
        {booking.auto_confirm_at
          ? ` If you do nothing, the repair is marked completed on ${formatDateTime(booking.auto_confirm_at)}.`
          : ""}
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => setMode("confirm")}>Confirm repair is done</Button>
        <Button variant="outline" onClick={() => setMode("dispute")}>
          Report a problem
        </Button>
      </div>
      <Dialog open={mode !== null} onOpenChange={(open) => (open ? null : setMode(null))}>
        <DialogContent>
          <DialogTitle>{mode === "confirm" ? "Confirm the repair is done?" : "Report a problem"}</DialogTitle>
          <DialogDescription>
            {mode === "confirm"
              ? "The booking is marked completed. This cannot be undone."
              : "Describe what is still wrong. A Mufta.az admin reviews it and decides whether the repair is complete or goes back to the garage."}
          </DialogDescription>
          {mode === "dispute" ? (
            <TextAreaField
              label="What is still wrong"
              hint="At least 10 characters."
              rows={4}
              maxLength={2000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          ) : null}
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setMode(null)}>
              Back
            </Button>
            <Button
              onClick={() => void submit()}
              disabled={busy || (mode === "dispute" && reason.trim().length < 10)}
            >
              {busy ? "Saving…" : mode === "confirm" ? "Confirm" : "Send report"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
