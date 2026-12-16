import { useState } from "react";
import type { FormEvent } from "react";
import { Navigate } from "react-router";

import { Button } from "@/components/ui/button";
import type { User } from "@/features/accounts/api";
import { FormError, FormField } from "@/features/accounts/FormField";
import { formatDate } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import { Empty, Page, SelectField } from "@/features/repairs/ui";
import { useToast } from "@/shared/ui/toaster";

import { AdminNav } from "./AdminNav";
import { adminUsersApi } from "./api";
import type { AdminUser, Role, UserFilter } from "./api";
import { describeAdminError } from "./errors";
import { Badge, ReasonDialog } from "./parts";

const ROLES: Record<Role, string> = { CUSTOMER: "Customer", GARAGE_STAFF: "Garage staff", ADMIN: "Admin" };

/** /admin/users: find accounts and disable or enable them. Admins only (the API enforces it). */
export function AdminUsersPage({ user }: { user: User }) {
  const [filter, setFilter] = useState<UserFilter>({ q: "", role: "", active: "" });
  const [search, setSearch] = useState("");
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;

  function submit(event: FormEvent) {
    event.preventDefault();
    setFilter((f) => ({ ...f, q: search }));
  }

  return (
    <Page
      title="Users"
      intro="Disabling an account logs it out everywhere and stops it logging in until you enable it again. Admin accounts are managed with the command-line tool."
    >
      <AdminNav />
      <form role="search" onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="min-w-56 flex-1">
          <FormField label="Search by email or name" type="search" value={search} maxLength={100} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <SelectField label="Role" value={filter.role} onChange={(e) => setFilter((f) => ({ ...f, role: e.target.value as Role | "" }))}>
          <option value="">All</option>
          {(Object.keys(ROLES) as Role[]).map((r) => (
            <option key={r} value={r}>
              {ROLES[r]}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Account"
          value={filter.active}
          onChange={(e) => setFilter((f) => ({ ...f, active: e.target.value as UserFilter["active"] }))}
        >
          <option value="">All</option>
          <option value="true">Active</option>
          <option value="false">Disabled</option>
        </SelectField>
        <Button type="submit" variant="outline">
          Search
        </Button>
      </form>
      <UserList filter={filter} />
    </Page>
  );
}

function UserList({ filter }: { filter: UserFilter }) {
  const list = usePagedList<AdminUser>(`admin-users:${JSON.stringify(filter)}`, (offset, signal) =>
    adminUsersApi.list(filter, offset, { signal }),
  );
  if (list.status === "loading") return <p role="status">Loading…</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeAdminError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>No users match.</Empty>;
  return (
    <>
      <ul className="grid gap-3">
        {list.items.map((u) => (
          <UserItem key={u.id} user={u} onChanged={list.replace} />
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

function UserItem({ user, onChanged }: { user: AdminUser; onChanged: (u: AdminUser) => void }) {
  const toast = useToast();
  const [disabling, setDisabling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function enable() {
    setBusy(true);
    setError(null);
    try {
      onChanged(await adminUsersApi.enable(user.id));
      toast({ title: "Account enabled" });
    } catch (err) {
      setError(describeAdminError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5">
      <article aria-label={`${user.full_name} (${user.email})`} className="grid gap-2">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-semibold">{user.full_name}</p>
            <p className="text-sm break-all text-slate-600">
              {user.email}
              {user.phone ? ` · ${user.phone}` : ""}
            </p>
            <p className="text-xs text-slate-500">
              Joined {formatDate(user.created_at)}
              {user.last_seen_at ? ` · last active ${formatDate(user.last_seen_at)}` : " · not logged in"}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge label={ROLES[user.role]} tone="bg-slate-100 text-slate-800" />
            {user.is_active ? null : <Badge label="Disabled" tone="bg-red-100 text-red-800" />}
            {user.role === "ADMIN" ? null : user.is_active ? (
              <Button variant="outline" onClick={() => setDisabling(true)}>
                Disable
              </Button>
            ) : (
              <Button variant="outline" disabled={busy} onClick={() => void enable()}>
                {busy ? "Enabling…" : "Enable"}
              </Button>
            )}
          </div>
        </div>
        <FormError message={error} />
      </article>
      <ReasonDialog
        open={disabling}
        onOpenChange={setDisabling}
        title={`Disable ${user.full_name}?`}
        description="They are logged out at once and cannot log in until you enable the account again. Their requests, bookings and posts stay."
        confirmLabel="Disable account"
        busyLabel="Disabling…"
        onConfirm={async (reason) => {
          onChanged(await adminUsersApi.disable(user.id, reason));
          toast({ title: "Account disabled" });
        }}
      />
    </li>
  );
}
