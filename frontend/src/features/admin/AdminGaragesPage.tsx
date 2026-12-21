import { lazy, Suspense, useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import type { User } from "@/features/accounts/api";
import { FormError, FormField } from "@/features/accounts/FormField";
import { garagesApi } from "@/features/garages/api";
import type { ServiceCategory } from "@/features/garages/api";
import { formatDate } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import type { Photo } from "@/features/repairs/api";
import { PhotoGallery } from "@/features/repairs/photos";
import { Card, Detail, Empty, Loaded, Page, SelectField, TextAreaField } from "@/features/repairs/ui";
import { useResource } from "@/shared/api/useResource";
import { inAzerbaijan } from "@/shared/map/azerbaijan";
import type { LatLon } from "@/shared/map/azerbaijan";
import { useToast } from "@/shared/ui/toastContext";

import { AdminNav } from "./AdminNav";
import { adminGaragesApi } from "./api";
import type { AdminGarage, GarageFilter, NewGarage, VerificationStatus } from "./api";
import { AuditHistory } from "./AdminAuditLogPage";
import { describeAdminError } from "./errors";
import { Badge, ReasonDialog, VerificationBadge } from "./parts";
import { VERIFICATION_LABELS } from "./verification";

const GarageMap = lazy(() => import("@/features/garages/GarageMap"));

/** /admin/garages: every garage, with search and a status filter. Admins only (the API enforces it). */
export function AdminGaragesPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const [filter, setFilter] = useState<GarageFilter>({ q: "", status: "", includeDemo: false });
  const [search, setSearch] = useState("");
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;

  function submit(event: FormEvent) {
    event.preventDefault();
    setFilter((f) => ({ ...f, q: search }));
  }

  return (
    <Page
      title={t("Garages")}
      intro={t("A garage is listed and receives requests only once verified. Suspending it takes it off the site.")}
      actions={
        <Button asChild>
          <Link to="/admin/garages/new">{t("New garage")}</Link>
        </Button>
      }
    >
      <AdminNav />
      <form role="search" onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="min-w-56 flex-1">
          <FormField label={t("Search by name")} type="search" value={search} maxLength={100} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <SelectField
          label={t("Status")}
          value={filter.status}
          onChange={(e) => setFilter((f) => ({ ...f, status: e.target.value as VerificationStatus | "" }))}
        >
          <option value="">{t("All")}</option>
          {(Object.keys(VERIFICATION_LABELS) as VerificationStatus[]).map((s) => (
            <option key={s} value={s}>
              {t(VERIFICATION_LABELS[s])}
            </option>
          ))}
        </SelectField>
        <label className="flex h-10 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={filter.includeDemo}
            onChange={(e) => setFilter((f) => ({ ...f, includeDemo: e.target.checked }))}
          />
          {t("Include demo garages")}
        </label>
        <Button type="submit" variant="outline">
          {t("Search")}
        </Button>
      </form>
      <GarageList filter={filter} />
    </Page>
  );
}

function GarageList({ filter }: { filter: GarageFilter }) {
  const { t } = useTranslation();
  const list = usePagedList<AdminGarage>(`admin-garages:${JSON.stringify(filter)}`, (offset, signal) =>
    adminGaragesApi.list(filter, offset, { signal }),
  );
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeAdminError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{t("No garages match.")}</Empty>;
  return (
    <>
      <p className="text-sm text-slate-600">
        {t("{{count}} garages", { count: list.total })}
      </p>
      <ul className="grid gap-3">
        {list.items.map((garage) => (
          <li key={garage.id}>
            <Link
              to={`/admin/garages/${garage.id}`}
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white p-5 hover:border-sky-300"
            >
              <span>
                <span className="block font-semibold">{garage.name}</span>
                <span className="text-sm text-slate-600">
                  {[garage.district, garage.city].filter(Boolean).join(", ")} · {t("added {{date}}", { date: formatDate(garage.created_at) })}
                </span>
              </span>
              <span className="flex items-center gap-2">
                {garage.is_demo ? <Badge label={t("Demo")} tone="bg-slate-200 text-slate-700" /> : null}
                <VerificationBadge status={garage.verification_status} />
              </span>
            </Link>
          </li>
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

// --- New garage ----------------------------------------------------------------------

type Draft = {
  name: string;
  description: string;
  phone: string;
  email: string;
  address_line: string;
  city: string;
  district: string;
  latitude: string;
  longitude: string;
  owner_email: string;
  owner_name: string;
  owner_password: string;
};

const EMPTY: Draft = {
  name: "",
  description: "",
  phone: "",
  email: "",
  address_line: "",
  city: "Bakı",
  district: "",
  latitude: "",
  longitude: "",
  owner_email: "",
  owner_name: "",
  owner_password: "",
};

/** Parses the typed coordinates; null when they are not two numbers. */
function point(draft: Draft): LatLon | null {
  const lat = Number(draft.latitude);
  const lon = Number(draft.longitude);
  if (draft.latitude.trim() === "" || draft.longitude.trim() === "" || Number.isNaN(lat) || Number.isNaN(lon)) {
    return null;
  }
  return { lat, lon };
}

function optional(value: string): string | undefined {
  const trimmed = value.trim();
  return trimmed === "" ? undefined : trimmed;
}

/** /admin/garages/new: create a PENDING garage and its owner's account. */
export function AdminNewGaragePage({ user }: { user: User }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const toast = useToast();
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;

  const set = (field: keyof Draft) => (e: { target: { value: string } }) =>
    setDraft((d) => ({ ...d, [field]: e.target.value }));
  const location = point(draft);
  const outside = location !== null && !inAzerbaijan(location);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (location === null || outside) {
      setError(t("Pick the garage's location in Azerbaijan on the map, or type its coordinates."));
      return;
    }
    const body: NewGarage = {
      name: draft.name.trim(),
      description: optional(draft.description),
      phone: optional(draft.phone),
      email: optional(draft.email),
      address_line: draft.address_line.trim(),
      city: draft.city.trim(),
      district: optional(draft.district),
      latitude: Number(location.lat.toFixed(6)),
      longitude: Number(location.lon.toFixed(6)),
      owner: { email: draft.owner_email.trim(), full_name: draft.owner_name.trim(), password: draft.owner_password },
    };
    setBusy(true);
    setError(null);
    try {
      const created = await adminGaragesApi.create(body);
      toast({ title: `${created.name} created`, description: t("It is pending: verify it to list it.") });
      navigate(`/admin/garages/${created.id}`);
    } catch (err) {
      setError(describeAdminError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page
      title={t("New garage")}
      intro={t("The garage starts as pending. Its owner can log in at once with the password you set here; give it to them privately.")}
      back={{ to: "/admin/garages", label: t("Garages") }}
    >
      <form onSubmit={(e) => void submit(e)} className="grid gap-6" noValidate>
        <Card title={t("Garage")}>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label={t("Name")} required maxLength={120} value={draft.name} onChange={set("name")} />
            <FormField label={t("Business phone (optional)")} type="tel" placeholder="+994501234567" value={draft.phone} onChange={set("phone")} />
            <FormField label={t("Business email (optional)")} type="email" value={draft.email} onChange={set("email")} />
            <FormField label={t("Address")} required maxLength={255} value={draft.address_line} onChange={set("address_line")} />
            <FormField label={t("City")} required maxLength={80} value={draft.city} onChange={set("city")} />
            <FormField label={t("District (optional)")} maxLength={80} value={draft.district} onChange={set("district")} />
          </div>
          <div className="mt-4">
            <TextAreaField label={t("Description (optional)")} rows={3} maxLength={2000} value={draft.description} onChange={set("description")} />
          </div>
        </Card>

        <Card title={t("Location")}>
          <div className="grid gap-4">
            <p className="text-sm text-slate-600">{t("Click the map where the garage is, or type its coordinates.")}</p>
            <Suspense fallback={<div className="h-72 rounded-xl bg-slate-100" />}>
              <GarageMap
                label={t("Pick where the garage is")}
                className="h-72 overflow-hidden rounded-xl"
                origin={location && !outside ? location : null}
                onPick={(p) => setDraft((d) => ({ ...d, latitude: p.lat.toFixed(6), longitude: p.lon.toFixed(6) }))}
                linkToProfiles={false}
                garages={[]}
              />
            </Suspense>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label={t("Latitude")} inputMode="decimal" value={draft.latitude} onChange={set("latitude")} />
              <FormField label={t("Longitude")} inputMode="decimal" value={draft.longitude} onChange={set("longitude")} />
            </div>
            {outside ? <p className="text-sm text-red-700">{t("That location is outside Azerbaijan.")}</p> : null}
          </div>
        </Card>

        <Card title={t("Owner account")}>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label={t("Owner's full name")} required maxLength={120} value={draft.owner_name} onChange={set("owner_name")} />
            <FormField label={t("Owner's login email")} type="email" required autoComplete="off" value={draft.owner_email} onChange={set("owner_email")} />
            <FormField
              label={t("Initial password")}
              type="password"
              required
              autoComplete="new-password"
              hint={t("At least 10 characters.")}
              value={draft.owner_password}
              onChange={set("owner_password")}
            />
          </div>
        </Card>

        <FormError message={error} />
        <div className="flex justify-end">
          <Button type="submit" disabled={busy}>
            {busy ? t("Creating…") : t("Create garage")}
          </Button>
        </div>
      </form>
    </Page>
  );
}

// --- One garage ----------------------------------------------------------------------

/** /admin/garages/:garageId: details, verification, services and history. */
export function AdminGaragePage({ user }: { user: User }) {
  const { garageId = "" } = useParams();
  const garage = useResource(`admin-garage:${garageId}`, (signal) => adminGaragesApi.get(garageId, { signal }));
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Loaded resource={garage}>
      {(data) => <GarageDetails garage={data} onChange={garage.set} />}
    </Loaded>
  );
}

function GarageDetails({ garage, onChange }: { garage: AdminGarage; onChange: (g: AdminGarage) => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [suspending, setSuspending] = useState(false);
  const [removing, setRemoving] = useState<Photo | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Changing the key reloads the history after an action.
  const [historyKey, setHistoryKey] = useState(0);

  function changed(updated: AdminGarage, title: string) {
    onChange(updated);
    setHistoryKey((n) => n + 1);
    toast({ title });
  }

  async function verify() {
    setBusy(true);
    setError(null);
    try {
      changed(await adminGaragesApi.verify(garage.id), t("Garage verified"));
    } catch (err) {
      setError(describeAdminError(err));
    } finally {
      setBusy(false);
    }
  }

  const status = garage.verification_status;
  return (
    <Page
      title={garage.name}
      intro={
        <span className="flex flex-wrap items-center gap-2">
          <VerificationBadge status={status} />
          {garage.is_demo ? <Badge label={t("Demo")} tone="bg-slate-200 text-slate-700" /> : null}
          {status === "VERIFIED" ? (
            <Link to={`/garages/${garage.slug}`} className="text-sm text-sky-700 hover:underline">
              {t("Public page")}
            </Link>
          ) : null}
        </span>
      }
      back={{ to: "/admin/garages", label: t("Garages") }}
      actions={
        <div className="flex gap-2">
          {status !== "VERIFIED" && !garage.is_demo ? (
            <Button disabled={busy} onClick={() => void verify()}>
              {busy ? t("Verifying…") : t("Verify")}
            </Button>
          ) : null}
          {status !== "SUSPENDED" ? (
            <Button variant="destructive" onClick={() => setSuspending(true)}>
              {t("Suspend")}
            </Button>
          ) : null}
        </div>
      }
    >
      <AdminNav />
      <FormError message={error} />
      <Card title={t("Details")}>
        <dl className="grid gap-4 sm:grid-cols-2">
          <Detail term={t("Address")}>
            {garage.address_line}, {[garage.district, garage.city].filter(Boolean).join(", ")}
          </Detail>
          <Detail term={t("Coordinates")}>
            {garage.latitude.toFixed(5)}, {garage.longitude.toFixed(5)}
          </Detail>
          <Detail term={t("Business phone")}>{garage.phone ?? "—"}</Detail>
          <Detail term={t("Business email")}>{garage.email ?? "—"}</Detail>
          <Detail term={t("Website")}>{garage.website ?? "—"}</Detail>
          <Detail term={t("Accepting requests")}>{garage.is_accepting_requests ? t("Yes") : t("No")}</Detail>
          <Detail term={t("Added")}>{formatDate(garage.created_at)}</Detail>
        </dl>
        {garage.description ? <p className="mt-4 whitespace-pre-line text-slate-700">{garage.description}</p> : null}
      </Card>

      <Card title={t("Staff")}>
        {garage.members.length === 0 ? (
          <p className="text-slate-600">{t("No staff accounts.")}</p>
        ) : (
          <ul className="grid gap-2">
            {garage.members.map((m) => (
              <li key={m.user_id} className="flex items-center justify-between gap-2">
                <span>{m.full_name}</span>
                <span className="text-sm text-slate-600">{m.role === "OWNER" ? t("Owner") : t("Staff")}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-slate-500">{t("Adding or removing staff is done with the command-line tool for now.")}</p>
      </Card>

      <ServicesCard garage={garage} onSaved={(g) => changed(g, t("Services saved"))} />

      <Card title={t("Photos")}>
        {garage.photos.length ? (
          <PhotoGallery photos={garage.photos} onRemove={setRemoving} />
        ) : (
          <p className="text-slate-600">{t("No photos yet")}</p>
        )}
      </Card>

      <Card title={t("History")}>
        <AuditHistory key={historyKey} entityId={garage.id} />
      </Card>

      <ReasonDialog
        open={removing !== null}
        onOpenChange={(open) => (open ? undefined : setRemoving(null))}
        title={t("Remove this photo?")}
        description={t("It is deleted for good and disappears from the garage's public page.")}
        confirmLabel={t("Remove photo")}
        busyLabel={t("Removing…")}
        onConfirm={async (reason) => {
          if (removing) changed(await adminGaragesApi.removePhoto(garage.id, removing.id, reason), t("Photo removed"));
        }}
      />
      <ReasonDialog
        open={suspending}
        onOpenChange={setSuspending}
        title={t("Suspend {{name}}?", { name: garage.name })}
        description={t("It leaves the garage list and receives no new requests. Its staff can still log in and finish bookings already made.")}
        confirmLabel={t("Suspend garage")}
        busyLabel={t("Suspending…")}
        onConfirm={async (reason) => changed(await adminGaragesApi.suspend(garage.id, reason), t("Garage suspended"))}
      />
    </Page>
  );
}

function ServicesCard({ garage, onSaved }: { garage: AdminGarage; onSaved: (g: AdminGarage) => void }) {
  const { t } = useTranslation();
  const categories = useResource("service-categories", (signal) => garagesApi.categories({ signal }));
  const [codes, setCodes] = useState<Set<string>>(() => new Set(garage.category_codes));
  const [radius, setRadius] = useState(String(garage.service_radius_km));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggle(code: string) {
    setCodes((current) => {
      const next = new Set(current);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    const km = Number(radius);
    if (!(km > 0 && km <= 500)) {
      setError(t("The service radius must be more than 0 and at most 500 km."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onSaved(await adminGaragesApi.setServices(garage.id, [...codes].sort(), km));
    } catch (err) {
      setError(describeAdminError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={t("Services")}>
      <form onSubmit={(e) => void save(e)} className="grid gap-4" noValidate>
        <p className="text-sm text-slate-600">
          {t("A verified garage receives requests in these categories within its service radius.")}
        </p>
        <Loaded resource={categories}>
          {(list: ServiceCategory[]) => (
            <fieldset className="grid gap-2 sm:grid-cols-2">
              <legend className="sr-only">{t("Service categories")}</legend>
              {list.map((c) => (
                <label key={c.code} className="flex items-center gap-2">
                  <input type="checkbox" checked={codes.has(c.code)} onChange={() => toggle(c.code)} />
                  {c.name_en}
                </label>
              ))}
            </fieldset>
          )}
        </Loaded>
        <div className="max-w-48">
          <FormField label={t("Service radius (km)")} inputMode="decimal" value={radius} onChange={(e) => setRadius(e.target.value)} />
        </div>
        <FormError message={error} />
        <div>
          <Button type="submit" variant="outline" disabled={busy}>
            {busy ? t("Saving…") : t("Save services")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
