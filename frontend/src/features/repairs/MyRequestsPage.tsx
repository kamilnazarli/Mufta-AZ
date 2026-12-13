import { Plus } from "lucide-react";
import { Link, Navigate } from "react-router";

import { Button } from "@/components/ui/button";
import type { User } from "@/features/accounts/api";
import { formatDate, pluralize } from "@/features/garages/format";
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
  const list = usePagedList<RepairRequest>("my-requests", (offset, signal) =>
    requestsApi.list(offset, { signal }),
  );

  return (
    <Page
      title="My Requests"
      intro="Describe a repair once and receive itemized offers from garages you choose."
      actions={
        <div className="flex gap-2">
          <Button asChild variant="outline" size="lg" className="h-10 px-4">
            <Link to="/cars">My cars</Link>
          </Button>
          <Button asChild variant="outline" size="lg" className="h-10 px-4">
            <Link to="/bookings">My bookings</Link>
          </Button>
          <Button asChild size="lg" className="h-10 px-4">
          <Link to="/requests/new">
            <Plus aria-hidden="true" /> New request
            </Link>
          </Button>
        </div>
      }
    >
      {list.status === "loading" ? (
        <p role="status" className="text-slate-500">
          Loading…
        </p>
      ) : list.status === "error" ? (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-900">
          {describeRepairError(list.error)}{" "}
          <Button variant="outline" size="sm" onClick={list.retry}>
            Try again
          </Button>
        </div>
      ) : list.items.length === 0 ? (
        <Empty>
          You have no repair requests yet.{" "}
          <Link to="/requests/new" className="text-sky-700 underline">
            Send your first request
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
                    : "Car"}{" "}
                  · {request.category?.name_en ?? "Repair"} · {request.district} ·{" "}
                  {formatDate(request.created_at)}
                </p>
                {request.status === "OPEN" ? (
                  <p className="mt-2 text-sm font-medium text-sky-800">
                    {request.live_quote_count === 0
                      ? `Sent to ${pluralize(request.recipients.length, "garage", "garages")}; no offers yet`
                      : `${pluralize(request.live_quote_count, "offer", "offers")} to compare`}
                  </p>
                ) : null}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {list.status === "ready" && list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {list.loadingMore ? "Loading…" : "Show more"}
        </Button>
      ) : null}
    </Page>
  );
}
