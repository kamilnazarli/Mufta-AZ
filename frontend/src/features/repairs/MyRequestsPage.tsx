import { Plus } from "lucide-react";
import { Link, Navigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import type { User } from "@/features/accounts/api";
import { formatDate, localName } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";

import { requestsApi } from "./api";
import type { RepairRequest } from "./api";
import { describeRepairError } from "./errors";
import { Empty, Page, StatusBadge } from "./ui";

/** /requests: the customer's repair requests. Garage staff and admins go to their own pages. */
export function MyRequestsPage({ user }: { user: User }) {
  if (user.role === "GARAGE_STAFF") return <Navigate to="/garage" replace />;
  if (user.role === "ADMIN") return <Navigate to="/admin/disputes" replace />;
  return <CustomerRequests />;
}

function CustomerRequests() {
  const { t } = useTranslation();
  const list = usePagedList<RepairRequest>("my-requests", (offset, signal) =>
    requestsApi.list(offset, { signal }),
  );

  return (
    <Page
      title={t("My Requests")}
      intro={t("Describe a repair once and receive itemized offers from garages you choose.")}
      actions={
        <div className="flex gap-2">
          <Button asChild variant="outline" size="lg" className="h-10 px-4">
            <Link to="/cars">{t("My cars")}</Link>
          </Button>
          <Button asChild variant="outline" size="lg" className="h-10 px-4">
            <Link to="/bookings">{t("My bookings")}</Link>
          </Button>
          <Button asChild size="lg" className="h-10 px-4">
          <Link to="/requests/new">
            <Plus aria-hidden="true" /> {t("New request")}
            </Link>
          </Button>
        </div>
      }
    >
      {list.status === "loading" ? (
        <p role="status" className="text-slate-500">
          {t("Loading…")}
        </p>
      ) : list.status === "error" ? (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-900">
          {describeRepairError(list.error)}{" "}
          <Button variant="outline" size="sm" onClick={list.retry}>
            {t("Try again")}
          </Button>
        </div>
      ) : list.items.length === 0 ? (
        <Empty>
          {t("You have no repair requests yet.")}{" "}
          <Link to="/requests/new" className="text-sky-700 underline">
            {t("Send your first request")}
          </Link>
          .
        </Empty>
      ) : (
        <ul className="grid gap-3">
          {list.items.map((request) => (
            <li key={request.id}>
              <Link
                to={`/requests/${request.id}`}
                className="block rounded-2xl border border-slate-200 bg-white p-5 transition-colors hover:border-sky-300"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-semibold">{request.title}</h2>
                  <StatusBadge status={request.status} />
                </div>
                <p className="mt-1 text-sm text-slate-600">
                  {request.vehicle
                    ? `${request.vehicle.make} ${request.vehicle.model} (${request.vehicle.year})`
                    : t("Car")}{" "}
                  · {request.category ? localName(request.category) : t("Repair")} · {request.district} ·{" "}
                  {formatDate(request.created_at)}
                </p>
                {request.status === "OPEN" ? (
                  <p className="mt-2 text-sm font-medium text-sky-800">
                    {request.live_quote_count === 0
                      ? t("Sent to {{count}} garages; no offers yet", { count: request.recipients.length })
                      : t("{{count}} offers to compare", { count: request.live_quote_count })}
                  </p>
                ) : null}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {list.status === "ready" && list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {list.loadingMore ? t("Loading…") : t("Show more")}
        </Button>
      ) : null}
    </Page>
  );
}
