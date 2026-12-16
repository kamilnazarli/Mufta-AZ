import { useState } from "react";
import { Link, Navigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { User } from "@/features/accounts/api";
import { FormError } from "@/features/accounts/FormField";
import { communityApi } from "@/features/community/api";
import type { CommunityReport, ReportAction } from "@/features/community/api";
import { formatDate } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import { describeRepairError } from "@/features/repairs/errors";
import { Empty, Page, TextAreaField } from "@/features/repairs/ui";
import { useToast } from "@/shared/ui/toaster";

import { AdminNav } from "./AdminNav";

/** /admin/reports: reported community posts and comments. Admins only (the API enforces it). */
export function AdminReportsPage({ user }: { user: User }) {
  const [status, setStatus] = useState<"OPEN" | "RESOLVED">("OPEN");
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page title="Community reports" intro="Reported content stays visible until you decide. Hiding it removes it for everyone.">
      <AdminNav />
      <div role="tablist" aria-label="Report status" className="flex gap-2">
        {(["OPEN", "RESOLVED"] as const).map((s) => (
          <Button key={s} role="tab" aria-selected={status === s} variant={status === s ? "default" : "outline"} onClick={() => setStatus(s)}>
            {s === "OPEN" ? "Open" : "Decided"}
          </Button>
        ))}
      </div>
      <ReportList status={status} />
    </Page>
  );
}

function ReportList({ status }: { status: "OPEN" | "RESOLVED" }) {
  const list = usePagedList<CommunityReport>(`reports:${status}`, (offset, signal) => communityApi.reports(status, offset, { signal }));
  if (list.status === "loading") return <p role="status">Loading…</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{status === "OPEN" ? "No open reports." : "No decided reports yet."}</Empty>;
  return (
    <>
      <ul className="grid gap-3">
        {list.items.map((r) => (
          <ReportItem key={r.id} report={r} onDecided={list.retry} />
        ))}
      </ul>
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          Show more
        </Button>
      ) : null}
    </>
  );
}

function ReportItem({ report, onDecided }: { report: CommunityReport; onDecided: () => void }) {
  const toast = useToast();
  const [action, setAction] = useState<ReportAction | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { content } = report;

  async function decide() {
    if (!action) return;
    setBusy(true);
    setError(null);
    try {
      await communityApi.resolve(report.id, action, note.trim());
      toast({ title: action === "HIDE" ? "Content hidden" : "Report dismissed" });
      setAction(null);
      onDecided();
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  async function unhide() {
    setBusy(true);
    try {
      await communityApi.unhide(report.id);
      toast({ title: `${content.kind === "POST" ? "Post" : "Comment"} shown again` });
      onDecided();
    } catch (err) {
      toast({ title: describeRepairError(err), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5">
      <article aria-label={`Report about a ${content.kind === "POST" ? "post" : "comment"} by ${content.author_name}`}>
        <p className="text-sm text-slate-600">
          {report.reporter_name} reported a {content.kind === "POST" ? "post" : "comment"} by {content.author_name} ·{" "}
          {formatDate(report.created_at)}
        </p>
        <p className="mt-1 font-medium">“{report.reason}”</p>
        <blockquote className="mt-3 rounded-lg bg-slate-50 p-3 text-sm">
          <Link to={`/community/${content.post_id}`} className="font-semibold text-sky-800 hover:underline">
            {content.title}
          </Link>
          <p className="mt-1 whitespace-pre-line text-slate-700">{content.text}</p>
          {content.deleted_by_author ? (
            <p className="mt-2 text-xs font-semibold text-slate-500">Deleted by the author · hidden from everyone</p>
          ) : null}
        </blockquote>
        {report.status === "OPEN" ? (
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="destructive" onClick={() => setAction("HIDE")}>
              Hide {content.kind === "POST" ? "post" : "comment"}
            </Button>
            <Button variant="outline" onClick={() => setAction("DISMISS")}>
              Keep it
            </Button>
          </div>
        ) : (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <p className="text-sm text-slate-600">
              {report.resolution === "DISMISS" ? "Kept" : content.hidden ? "Hidden" : "Hidden, then shown again"}
              {report.resolved_at ? ` · ${formatDate(report.resolved_at)}` : ""}
            </p>
            {content.hidden ? (
              <Button variant="outline" size="sm" disabled={busy} onClick={() => void unhide()}>
                Show again
              </Button>
            ) : null}
          </div>
        )}
      </article>

      <Dialog open={action !== null} onOpenChange={(open) => (open ? null : setAction(null))}>
        <DialogContent>
          <DialogTitle>{action === "HIDE" ? "Hide this content?" : "Keep this content?"}</DialogTitle>
          <DialogDescription>
            Every open report about it gets the same decision. {action === "HIDE" ? "It disappears for everyone." : ""}
          </DialogDescription>
          <TextAreaField label="Note for the record" rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAction(null)}>
              Cancel
            </Button>
            <Button variant={action === "HIDE" ? "destructive" : "default"} disabled={busy || note.trim().length < 3} onClick={() => void decide()}>
              {busy ? "Saving…" : action === "HIDE" ? "Hide" : "Keep"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </li>
  );
}
