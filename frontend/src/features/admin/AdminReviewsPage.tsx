import { useState } from "react";
import { Link, Navigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { User } from "@/features/accounts/api";
import { FormError } from "@/features/accounts/FormField";
import { formatDate } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import { describeRepairError } from "@/features/repairs/errors";
import { Stars } from "@/features/repairs/ReviewCard";
import { Empty, Page, TextAreaField } from "@/features/repairs/ui";
import { useToast } from "@/shared/ui/toastContext";

import { AdminNav } from "./AdminNav";
import { adminReviewsApi } from "./api";
import type { AdminReview } from "./api";

/** /admin/reviews: hide reviews that break the rules, or show them again. Admins only (the API enforces it). */
export function AdminReviewsPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const [hidden, setHidden] = useState(false);
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page title={t("Reviews")} intro={t("A hidden review leaves the garage page and its rating. Its author still sees it, marked hidden.")}>
      <AdminNav />
      <div role="tablist" aria-label={t("Review visibility")} className="flex gap-2">
        {[false, true].map((h) => (
          <Button key={String(h)} role="tab" aria-selected={hidden === h} variant={hidden === h ? "default" : "outline"} onClick={() => setHidden(h)}>
            {h ? t("Hidden") : t("Shown")}
          </Button>
        ))}
      </div>
      <ReviewList hidden={hidden} />
    </Page>
  );
}

function ReviewList({ hidden }: { hidden: boolean }) {
  const { t } = useTranslation();
  const list = usePagedList<AdminReview>(`admin-reviews:${hidden}`, (offset, signal) =>
    adminReviewsApi.list(hidden, offset, { signal }),
  );
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{hidden ? t("No hidden reviews.") : t("No reviews yet.")}</Empty>;
  return (
    <>
      <ul className="grid gap-3">
        {list.items.map((review) => (
          <ReviewItem key={review.id} review={review} onChanged={list.retry} />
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

function ReviewItem({ review, onChanged }: { review: AdminReview; onChanged: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [hiding, setHiding] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      toast({ title: done });
      setHiding(false);
      onChanged();
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5">
      <article aria-label={t("Review of {{garage}} by {{author}}", { garage: review.garage_name, author: review.author_name })}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="flex flex-wrap items-center gap-2">
              <Stars rating={review.rating} />
              <Link to={`/garages/${review.garage_slug}`} className="font-semibold text-sky-800 hover:underline">
                {review.garage_name}
              </Link>
            </p>
            <p className="text-sm text-slate-600">
              {review.author_name}
              {review.is_demo ? ` · ${t("Demo")}` : ""} · {formatDate(review.created_at)}
            </p>
          </div>
          {review.hidden_at ? (
            <Button variant="outline" disabled={busy} onClick={() => void run(() => adminReviewsApi.unhide(review.id), t("Review shown again"))}>
              {t("Show again")}
            </Button>
          ) : (
            <Button variant="outline" onClick={() => setHiding(true)}>
              {t("Hide")}
            </Button>
          )}
        </div>
        {review.comment ? <p className="mt-2 whitespace-pre-line">{review.comment}</p> : null}
        {review.hidden_at ? (
          <p className="mt-2 text-sm text-slate-600">
            {t("Hidden {{date}}: {{reason}}", { date: formatDate(review.hidden_at), reason: review.hidden_reason })}
          </p>
        ) : null}
        {!hiding ? <FormError message={error} /> : null}
      </article>

      <Dialog open={hiding} onOpenChange={setHiding}>
        <DialogContent>
          <DialogTitle>{t("Hide this review?")}</DialogTitle>
          <DialogDescription>
            {t("It leaves the page and rating of {{garage}}. You can show it again later. The reason is kept for the record.", { garage: review.garage_name })}
          </DialogDescription>
          <TextAreaField label={t("Reason")} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setHiding(false)}>
              {t("Cancel")}
            </Button>
            <Button
              variant="destructive"
              disabled={busy || reason.trim().length < 3}
              onClick={() => void run(() => adminReviewsApi.hide(review.id, reason.trim()), t("Review hidden"))}
            >
              {busy ? t("Hiding…") : t("Hide review")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </li>
  );
}
