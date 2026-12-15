import { useState } from "react";
import { Navigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { User } from "@/features/accounts/api";
import { FormError } from "@/features/accounts/FormField";
import { usePagedList } from "@/features/garages/usePagedList";
import { AdminNav } from "@/features/admin/AdminNav";
import { useToast } from "@/shared/ui/toaster";

import { adminApi } from "./api";
import type { AdminDispute, DisputeResolution } from "./api";
import { BookingSummary, ProposalCard, Timeline } from "./BookingDetails";
import { describeRepairError } from "./errors";
import { Card, Empty, formatDateTime, Page, TextAreaField } from "./ui";

/** /admin/disputes: the queue of repairs a customer did not accept. Admins only (the API enforces it). */
export function AdminDisputesPage({ user }: { user: User }) {
  const [status, setStatus] = useState<"OPEN" | "RESOLVED">("OPEN");
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page title="Disputes" intro="Customers who did not accept a repair as done. Decide: completed, or back to repair.">
      <AdminNav />
      <div role="tablist" aria-label="Dispute status" className="flex gap-2">
        {(["OPEN", "RESOLVED"] as const).map((s) => (
          <Button key={s} role="tab" aria-selected={status === s} variant={status === s ? "default" : "outline"} onClick={() => setStatus(s)}>
            {s === "OPEN" ? "Open" : "Resolved"}
          </Button>
        ))}
      </div>
      <DisputeList status={status} />
    </Page>
  );
}

function DisputeList({ status }: { status: "OPEN" | "RESOLVED" }) {
  const list = usePagedList<AdminDispute & { id: string }>(`disputes:${status}`, async (offset, signal) => {
    const page = await adminApi.disputes(status, offset, { signal });
    return { ...page, items: page.items.map((item) => ({ ...item, id: item.dispute.id })) };
  });
  if (list.status === "loading") return <p role="status">Loading…</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{status === "OPEN" ? "No open disputes." : "No resolved disputes yet."}</Empty>;
  return (
    <div className="grid gap-8">
      {list.items.map((item) => (
        <DisputeItem key={item.id} item={item} onResolved={list.retry} />
      ))}
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          Show more
        </Button>
      ) : null}
    </div>
  );
}

function DisputeItem({ item, onResolved }: { item: AdminDispute; onResolved: () => void }) {
  const { dispute, booking } = item;
  const toast = useToast();
  const [choice, setChoice] = useState<DisputeResolution | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function resolve() {
    if (!choice) return;
    setBusy(true);
    setError(null);
    try {
      await adminApi.resolve(dispute.id, choice, note);
      toast({ title: "Dispute resolved" });
      setChoice(null);
      onResolved();
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={`Dispute about ${booking.request.title}`} className="grid gap-4 rounded-2xl border border-slate-300 bg-slate-100/60 p-4">
      <Card title={`${booking.request.title} · ${booking.garage?.name ?? "Garage"} · ${booking.customer_name}`} tone={dispute.status === "OPEN" ? "attention" : "default"}>
        <p className="text-sm text-slate-600">Reported {formatDateTime(dispute.created_at)}</p>
        <p className="mt-2 whitespace-pre-line">{dispute.reason}</p>
        {dispute.status === "OPEN" ? (
          <div className="mt-4 flex flex-wrap gap-2">
            <Button onClick={() => setChoice("COMPLETED")}>Mark completed</Button>
            <Button variant="outline" onClick={() => setChoice("BACK_TO_REPAIR")}>
              Send back to repair
            </Button>
          </div>
        ) : (
          <p className="mt-3 font-medium">
            Decision: {dispute.resolution === "COMPLETED" ? "completed" : "back to repair"}
            {dispute.resolution_note ? ` — ${dispute.resolution_note}` : ""}
          </p>
        )}
      </Card>
      <BookingSummary booking={booking} audience="admin" />
      <Timeline booking={booking} />
      {booking.proposals.map((p) => (
        <ProposalCard key={p.id} proposal={p} />
      ))}
      <Dialog open={choice !== null} onOpenChange={(open) => (open ? null : setChoice(null))}>
        <DialogContent>
          <DialogTitle>{choice === "COMPLETED" ? "Mark the repair completed?" : "Send the repair back to the garage?"}</DialogTitle>
          <DialogDescription>Both the customer and the garage will see your note.</DialogDescription>
          <TextAreaField label="Decision note" hint="At least 3 characters." rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setChoice(null)}>
              Back
            </Button>
            <Button onClick={() => void resolve()} disabled={busy || note.trim().length < 3}>
              {busy ? "Saving…" : "Decide"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </section>
  );
}
