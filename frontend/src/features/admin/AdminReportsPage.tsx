import { useState } from "react";
import { Link, Navigate } from "react-router";
import { useTranslation } from "react-i18next";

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
import { useToast } from "@/shared/ui/toastContext";

import { AdminNav } from "./AdminNav";

/** /admin/reports: reported community posts and comments. Admins only (the API enforces it). */
export function AdminReportsPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const [status, setStatus] = useState<"OPEN" | "RESOLVED">("OPEN");
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page title={t("Community reports")} intro={t("Reported content stays visible until you decide. Hiding it removes it for everyone.")}>
      <AdminNav />
      <div role="tablist" aria-label={t("Report status")} className="flex gap-2">
        {(["OPEN", "RESOLVED"] as const).map((s) => (
          <Button key={s} role="tab" aria-selected={status === s} variant={status === s ? "default" : "outline"} onClick={() => setStatus(s)}>
            {s === "OPEN" ? t("Open") : t("Decided")}
          </Button>
        ))}
      </div>
      <ReportList status={status} />
    </Page>
  );
}

function ReportList({ status }: { status: "OPEN" | "RESOLVED" }) {
  const { t } = useTranslation();
  const list = usePagedList<CommunityReport>(`reports:${status}`, (offset, signal) => communityApi.reports(status, offset, { signal }));
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{status === "OPEN" ? t("No open reports.") : t("No decided reports yet.")}</Empty>;
  return (
    <>
      <ul className="grid gap-3">
        {list.items.map((r) => (
          <ReportItem key={r.id} report={r} onDecided={list.retry} />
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

function ReportItem({ report, onDecided }: { report: CommunityReport; onDecided: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [action, setAction] = useState<ReportAction | null>(null);
  const [deleting, setDeleting] = useState(false);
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
      toast({ title: action === "HIDE" ? t("Content hidden") : t("Report dismissed") });
      setAction(null);
      onDecided();
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await communityApi.deleteReport(report.id);
      toast({ title: t("Report deleted") });
      setDeleting(false);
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
      toast({ title: content.kind === "POST" ? t("Post shown again") : t("Comment shown again") });
      onDecided();
    } catch (err) {
      toast({ title: describeRepairError(err), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5">
      <article aria-label={content.kind === "POST" ? t("Report about a post by {{name}}", { name: content.author_name }) : t("Report about a comment by {{name}}", { name: content.author_name })}>
        <p className="text-sm text-slate-600">
          {content.kind === "POST"
            ? t("{{reporter}} reported a post by {{author}}", { reporter: report.reporter_name, author: content.author_name })
            : t("{{reporter}} reported a comment by {{author}}", { reporter: report.reporter_name, author: content.author_name })}{" "}
          ·{" "}
          {formatDate(report.created_at)}
        </p>
        <p className="mt-1 font-medium">“{report.reason}”</p>
        <blockquote className="mt-3 rounded-lg bg-slate-50 p-3 text-sm">
          <Link to={`/community/${content.post_id}`} className="font-semibold text-sky-800 hover:underline">
            {content.title}
          </Link>
          <p className="mt-1 whitespace-pre-line text-slate-700">{content.text}</p>
          {content.deleted_by_author ? (
            <p className="mt-2 text-xs font-semibold text-slate-500">{t("Deleted by the author · hidden from everyone")}</p>
          ) : null}
        </blockquote>
        {report.status === "OPEN" ? (
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="destructive" onClick={() => setAction("HIDE")}>
              {content.kind === "POST" ? t("Hide post") : t("Hide comment")}
            </Button>
            <Button variant="outline" onClick={() => setAction("DISMISS")}>
              {t("Keep it")}
            </Button>
            <Button variant="ghost" onClick={() => setDeleting(true)}>
              {t("Delete report")}
            </Button>
          </div>
        ) : (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <p className="text-sm text-slate-600">
              {report.resolution === "DISMISS" ? t("Kept") : content.hidden ? t("Hidden") : t("Hidden, then shown again")}
              {report.resolved_at ? ` · ${formatDate(report.resolved_at)}` : ""}
            </p>
            {content.hidden ? (
              <Button variant="outline" size="sm" disabled={busy} onClick={() => void unhide()}>
                {t("Show again")}
              </Button>
            ) : null}
            <Button variant="ghost" size="sm" disabled={busy} onClick={() => setDeleting(true)}>
              {t("Delete report")}
            </Button>
          </div>
        )}
      </article>

      <Dialog open={action !== null} onOpenChange={(open) => (open ? null : setAction(null))}>
        <DialogContent>
          <DialogTitle>{action === "HIDE" ? t("Hide this content?") : t("Keep this content?")}</DialogTitle>
          <DialogDescription>
            {t("Every open report about it gets the same decision.")} {action === "HIDE" ? t("It disappears for everyone.") : ""}
          </DialogDescription>
          <TextAreaField label={t("Note for the record")} rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAction(null)}>
              {t("Cancel")}
            </Button>
            <Button variant={action === "HIDE" ? "destructive" : "default"} disabled={busy || note.trim().length < 3} onClick={() => void decide()}>
              {busy ? t("Saving…") : action === "HIDE" ? t("Hide") : t("Keep")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={deleting} onOpenChange={(open) => (open ? null : setDeleting(false))}>
        <DialogContent>
          <DialogTitle>{t("Delete this report?")}</DialogTitle>
          <DialogDescription>
            {t("It is removed from this list for good. The post or comment stays as it is. The audit log keeps a record.")}
          </DialogDescription>
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setDeleting(false)}>
              {t("Cancel")}
            </Button>
            <Button variant="destructive" disabled={busy} onClick={() => void remove()}>
              {busy ? t("Deleting…") : t("Delete")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </li>
  );
}
