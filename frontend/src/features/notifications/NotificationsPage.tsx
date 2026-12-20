import { useState } from "react";
import { useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import type { User } from "@/features/accounts/api";
import { usePagedList } from "@/features/garages/usePagedList";
import { describeRepairError } from "@/features/repairs/errors";
import { formatDateTime } from "@/features/repairs/format";
import { Empty, Page } from "@/features/repairs/ui";
import { cn } from "@/lib/utils";

import { notificationsApi } from "./api";
import type { AppNotification } from "./api";
import { describeNotification } from "./describe";
import { refreshBell } from "./refreshBell";

/** /notifications: everything that happened on your requests, bookings, messages and posts. */
export function NotificationsPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const list = usePagedList<AppNotification>("notifications", (offset, signal) => notificationsApi.list(offset, { signal }));
  const [busy, setBusy] = useState(false);

  async function open(n: AppNotification, to: string | null) {
    if (!n.read) await notificationsApi.markRead(n.id).catch(() => undefined); // opening still works
    if (to) void navigate(to);
    else {
      list.retry();
      refreshBell();
    }
  }

  async function readAll() {
    setBusy(true);
    try {
      await notificationsApi.markAllRead();
      refreshBell();
      list.retry();
    } finally {
      setBusy(false);
    }
  }

  const anyUnread = list.status === "ready" && list.items.some((n) => !n.read);
  return (
    <Page
      title={t("Notifications")}
      intro={t("Updates on your requests, bookings, messages and posts. Shown here only: no email or SMS yet.")}
      actions={
        anyUnread ? (
          <Button variant="outline" onClick={() => void readAll()} disabled={busy}>
            {t("Mark all as read")}
          </Button>
        ) : null
      }
    >
      {list.status === "loading" ? <p role="status">{t("Loading…")}</p> : null}
      {list.status === "error" ? <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p> : null}
      {list.status === "ready" && list.items.length === 0 ? <Empty>{t("Nothing yet. We will tell you here when something happens.")}</Empty> : null}
      {list.status === "ready" && list.items.length > 0 ? (
        <ul className="grid gap-2">
          {list.items.map((n) => {
            const { text, to } = describeNotification(n, user.role);
            return (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={() => void open(n, to)}
                  className={cn(
                    "flex w-full items-start justify-between gap-4 rounded-xl border p-4 text-left hover:border-sky-300",
                    n.read ? "border-slate-200 bg-white text-slate-600" : "border-sky-200 bg-sky-50 font-medium text-slate-900",
                  )}
                >
                  <span>
                    {n.read ? null : <span className="sr-only">{t("Unread:")} </span>}
                    {text}
                  </span>
                  <span className="shrink-0 text-xs text-slate-500">{formatDateTime(n.created_at)}</span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
      {list.status === "ready" && list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {t("Show more")}
        </Button>
      ) : null}
    </Page>
  );
}
