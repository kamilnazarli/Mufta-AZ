import { useState } from "react";
import { Navigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { User } from "@/features/accounts/api";
import { FormError } from "@/features/accounts/FormField";
import { usePagedList } from "@/features/garages/usePagedList";
import { AdminNav } from "@/features/admin/AdminNav";
import { useToast } from "@/shared/ui/toastContext";

import { adminApi } from "./api";
import type { AdminDispute, DisputeResolution } from "./api";
import { BookingSummary, ProposalCard, Timeline } from "./BookingDetails";
import { describeRepairError } from "./errors";
import { formatDateTime } from "./format";
import { Card, Empty, Page, TextAreaField } from "./ui";

/** /admin/disputes: the queue of repairs a customer did not accept. Admins only (the API enforces it). */
export function AdminDisputesPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const [status, setStatus] = useState<"OPEN" | "RESOLVED">("OPEN");
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page title={t("Disputes")} intro={t("Customers who did not accept a repair as done. Decide: completed, or back to repair.")}>
      <AdminNav />
      <div role="tablist" aria-label={t("Dispute status")} className="flex gap-2">
        {(["OPEN", "RESOLVED"] as const).map((s) => (
          <Button key={s} role="tab" aria-selected={status === s} variant={status === s ? "default" : "outline"} onClick={() => setStatus(s)}>
            {s === "OPEN" ? t("Open") : t("Resolved")}
          </Button>
        ))}
      </div>
      <DisputeList status={status} />
    </Page>
  );
}

function DisputeList({ status }: { status: "OPEN" | "RESOLVED" }) {
  const { t } = useTranslation();
  const list = usePagedList<AdminDispute & { id: string }>(`disputes:${status}`, async (offset, signal) => {
    const page = await adminApi.disputes(status, offset, { signal });
    return { ...page, items: page.items.map((item) => ({ ...item, id: item.dispute.id })) };
  });
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{status === "OPEN" ? t("No open disputes.") : t("No resolved disputes yet.")}</Empty>;
  return (
    <div className="grid gap-8">
      {list.items.map((item) => (
        <DisputeItem key={item.id} item={item} onResolved={list.retry} />
      ))}
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {t("Show more")}
        </Button>
      ) : null}
    </div>
  );
}

function DisputeItem({ item, onResolved }: { item: AdminDispute; onResolved: () => void }) {
  const { t } = useTranslation();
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
      toast({ title: t("Dispute resolved") });
      setChoice(null);
      onResolved();
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={t("Dispute about {{title}}", { title: booking.request.title })} className="grid gap-4 rounded-2xl border border-slate-300 bg-slate-100/60 p-4">
      <Card title={`${booking.request.title} · ${booking.garage?.name ?? t("Garage")} · ${booking.customer_name}`} tone={dispute.status === "OPEN" ? "attention" : "default"}>
        <p className="text-sm text-slate-600">{t("Reported {{date}}", { date: formatDateTime(dispute.created_at) })}</p>
        <p className="mt-2 whitespace-pre-line">{dispute.reason}</p>
        {dispute.status === "OPEN" ? (
          <div className="mt-4 flex flex-wrap gap-2">
            <Button onClick={() => setChoice("COMPLETED")}>{t("Mark completed")}</Button>
            <Button variant="outline" onClick={() => setChoice("BACK_TO_REPAIR")}>
              {t("Send back to repair")}
            </Button>
          </div>
        ) : (
          <p className="mt-3 font-medium">
            {dispute.resolution === "COMPLETED" ? t("Decision: completed") : t("Decision: back to repair")}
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
          <DialogTitle>{choice === "COMPLETED" ? t("Mark the repair completed?") : t("Send the repair back to the garage?")}</DialogTitle>
          <DialogDescription>{t("Both the customer and the garage will see your note.")}</DialogDescription>
          <TextAreaField label={t("Decision note")} hint={t("At least 3 characters.")} rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setChoice(null)}>
              {t("Back")}
            </Button>
            <Button onClick={() => void resolve()} disabled={busy || note.trim().length < 3}>
              {busy ? t("Saving…") : t("Decide")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </section>
  );
}
