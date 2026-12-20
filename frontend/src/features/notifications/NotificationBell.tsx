import { useEffect, useState } from "react";
import { Bell } from "lucide-react";
import { Link, useLocation } from "react-router";
import { useTranslation } from "react-i18next";

import { cn } from "@/lib/utils";

import { notificationsApi } from "./api";
import { BELL_REFRESH_EVENT } from "./refreshBell";

const REFRESH_MS = 60_000;

/** The header bell with the unread count, refreshed every minute, on each page change and by `refreshBell`. */
export function NotificationBell({ className }: { className?: string }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const load = () =>
      notificationsApi
        .unreadCount({ signal: controller.signal })
        .then((r) => setUnread(r.unread))
        .catch(() => undefined); // the bell is a hint: a failed refresh keeps the last count
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    const refresh = () => void load();
    window.addEventListener(BELL_REFRESH_EVENT, refresh);
    return () => {
      window.removeEventListener(BELL_REFRESH_EVENT, refresh);
      controller.abort();
      window.clearInterval(timer);
    };
  }, [pathname]);

  const label = unread > 0 ? `Notifications, ${unread} unread` : t("Notifications");
  return (
    <Link
      to="/notifications"
      aria-label={label}
      className={cn("relative inline-flex size-10 items-center justify-center rounded-md text-slate-200 hover:bg-white/10 hover:text-white", className)}
    >
      <Bell aria-hidden="true" className="size-5" />
      {unread > 0 ? (
        <span aria-hidden="true" className="absolute -right-0.5 -top-0.5 min-w-5 rounded-full bg-amber-400 px-1 text-center text-xs font-bold leading-5 text-navy-950">
          {unread > 99 ? "99+" : unread}
        </span>
      ) : null}
    </Link>
  );
}
