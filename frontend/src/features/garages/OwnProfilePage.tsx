import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useParams } from "react-router";

import { Button } from "@/components/ui/button";
import { FormError, FormField } from "@/features/accounts/FormField";
import { describeRepairError } from "@/features/repairs/errors";
import { Card, Loaded, Page, TextAreaField } from "@/features/repairs/ui";
import { ApiError } from "@/shared/api/client";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toaster";

import { garagesApi } from "./api";
import type { ServiceCategory, WorkingHours } from "./api";
import { WEEKDAYS, formatTime } from "./format";
import { ownProfileApi } from "./ownProfileApi";
import type { OwnProfile, ProfileChanges, ServiceChoice } from "./ownProfileApi";

const PHONE = /^\+[1-9]\d{6,14}$/;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const WEBSITE = /^https?:\/\/[^\s/?#]+\.\S+$/;
const PRICE = /^\d+(\.\d{1,2})?$/;
const PRICE_MAX = 100_000;
const DESCRIPTION_MAX = 2000;

const MESSAGES: Record<string, string> = {
  owner_only: "Only the garage's owner can change its profile.",
  invalid_hours: "Closing time must be after opening time.",
  duplicate_weekday: "Give each day only once.",
  unknown_category: "One of the services is no longer offered on Mufta.az. Reload the page and choose again.",
  duplicate_category: "Choose each service only once.",
  invalid_radius: "The service radius must be between 0 and 500 km.",
  validation_error: "Some details are not valid. Check the fields and try again.",
};

function describe(error: unknown): string {
  if (error instanceof ApiError && MESSAGES[error.code]) return MESSAGES[error.code] ?? "";
  return describeRepairError(error);
}

/** /garage/:garageId/profile: the owner edits the garage's profile; other staff see it read-only. */
export function OwnProfilePage() {
  const { garageId = "" } = useParams();
  const profile = useResource(`own-profile:${garageId}`, (signal) => ownProfileApi.get(garageId, { signal }));
  return (
    <Loaded resource={profile}>{(loaded) => <ProfileEditor key={loaded.garage_id} initial={loaded} />}</Loaded>
  );
}

function ProfileEditor({ initial }: { initial: OwnProfile }) {
  const [profile, setProfile] = useState(initial);
  const id = profile.garage_id;
  return (
    <Page
      title="Garage profile"
      back={{ to: `/garage/${id}`, label: "Garage workspace" }}
      intro="What customers see on your garage's page, and which requests reach you."
      actions={
        profile.is_demo ? null : (
          <Button asChild variant="outline">
            <Link to={`/garages/${profile.slug}`}>View public page</Link>
          </Button>
        )
      }
    >
      {profile.can_edit ? null : (
        <p role="note" className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">
          Only the garage&apos;s owner can change the profile. Ask them if something needs to change.
        </p>
      )}
      <RequestsCard profile={profile} onSaved={setProfile} />
      <AboutCard profile={profile} onSaved={setProfile} />
      <HoursCard profile={profile} onSaved={setProfile} />
      <ServicesCard profile={profile} onSaved={setProfile} />
    </Page>
  );
}

type CardProps = { profile: OwnProfile; onSaved: (profile: OwnProfile) => void };

function RequestsCard({ profile, onSaved }: CardProps) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const accepting = profile.is_accepting_requests;

  async function toggle() {
    setBusy(true);
    setError(null);
    try {
      const saved = await ownProfileApi.update(profile.garage_id, { is_accepting_requests: !accepting });
      onSaved(saved);
      toast({ title: saved.is_accepting_requests ? "New requests resumed" : "New requests paused" });
    } catch (err) {
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="New requests" tone={accepting ? "default" : "attention"}>
      <div className="grid gap-3">
        <p className="font-medium">
          {accepting ? "Your garage is taking new requests." : "New requests are paused."}
        </p>
        <p className="text-sm text-slate-600">
          {accepting
            ? "Pause when you are on holiday or fully booked. While paused, customers cannot choose your garage and you cannot send new offers."
            : "Customers cannot choose your garage and you cannot send new offers. Offers you already sent and your bookings carry on as normal."}
        </p>
        {profile.verification_status === "VERIFIED" ? null : (
          <p className="text-sm text-amber-800">
            {profile.verification_status === "PENDING"
              ? "Your garage receives requests once Mufta.az has verified it."
              : "Your garage is suspended and does not receive requests. Contact Mufta.az."}
          </p>
        )}
        <FormError message={error} />
        {profile.can_edit ? (
          <div>
            <Button variant={accepting ? "outline" : "default"} disabled={busy} onClick={() => void toggle()}>
              {busy ? "Saving…" : accepting ? "Pause new requests" : "Resume new requests"}
            </Button>
          </div>
        ) : null}
      </div>
    </Card>
  );
}

function AboutCard({ profile, onSaved }: CardProps) {
  const toast = useToast();
  const [description, setDescription] = useState(profile.description ?? "");
  const [phone, setPhone] = useState(profile.phone ?? "");
  const [email, setEmail] = useState(profile.email ?? "");
  const [website, setWebsite] = useState(profile.website ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const phoneError = phone.trim() && !PHONE.test(phone.trim()) ? "Use the international format, e.g. +994501234567." : null;
  const emailError = email.trim() && !EMAIL.test(email.trim()) ? "Enter an email address such as info@garage.az." : null;
  const websiteError =
    website.trim() && !WEBSITE.test(website.trim()) ? "Start with https:// (or http://), e.g. https://garage.az." : null;
  const descriptionError =
    description.trim().length > DESCRIPTION_MAX ? `Use at most ${DESCRIPTION_MAX} characters.` : null;

  async function save(event: FormEvent) {
    event.preventDefault();
    if (phoneError || emailError || websiteError || descriptionError) {
      setError("Fix the marked fields first.");
      return;
    }
    const blankToNull = (value: string) => value.trim() || null;
    const changes: ProfileChanges = {
      description: blankToNull(description),
      phone: blankToNull(phone),
      email: blankToNull(email),
      website: blankToNull(website),
    };
    setBusy(true);
    setError(null);
    try {
      const saved = await ownProfileApi.update(profile.garage_id, changes);
      onSaved(saved);
      toast({ title: "Profile saved", description: "Customers see the changes at once." });
    } catch (err) {
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="About and contacts">
      <form onSubmit={(e) => void save(e)} className="grid gap-4" noValidate>
        <fieldset disabled={!profile.can_edit} className="grid gap-4">
          <legend className="sr-only">About and contacts</legend>
          <TextAreaField
            label="About the garage"
            rows={5}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            hint="What you repair, makes you know well, since when. Shown on your public page."
            error={descriptionError}
          />
          <div className="grid gap-4 sm:grid-cols-3">
            <FormField
              label="Public phone"
              type="tel"
              autoComplete="off"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              hint="+994…"
              error={phoneError}
            />
            <FormField
              label="Public email"
              type="email"
              autoComplete="off"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              error={emailError}
            />
            <FormField
              label="Website"
              type="url"
              value={website}
              onChange={(e) => setWebsite(e.target.value)}
              error={websiteError}
            />
          </div>
        </fieldset>
        <dl className="grid gap-1 rounded-xl bg-slate-50 p-4 text-sm">
          <dt className="font-medium">
            {profile.name} · {[profile.address_line, profile.district, profile.city].filter(Boolean).join(", ")}
          </dt>
          <dd className="text-slate-600">To change the garage&apos;s name, address or map location, contact Mufta.az.</dd>
        </dl>
        <FormError message={error} />
        {profile.can_edit ? (
          <div>
            <Button type="submit" disabled={busy}>
              {busy ? "Saving…" : "Save profile"}
            </Button>
          </div>
        ) : null}
      </form>
    </Card>
  );
}

type DayRow = { open: boolean; opensAt: string; closesAt: string };

function HoursCard({ profile, onSaved }: CardProps) {
  const toast = useToast();
  const [days, setDays] = useState<DayRow[]>(() => {
    const byDay = new Map(profile.working_hours.map((h) => [h.weekday, h]));
    return WEEKDAYS.map((_, weekday) => {
      const slot = byDay.get(weekday);
      return slot
        ? { open: true, opensAt: formatTime(slot.opens_at), closesAt: formatTime(slot.closes_at) }
        : { open: false, opensAt: "09:00", closesAt: "18:00" };
    });
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const dayError = (day: DayRow) =>
    day.open && (!day.opensAt || !day.closesAt || day.closesAt <= day.opensAt) ? "Closing time must be after opening time." : null;
  const update = (weekday: number, change: Partial<DayRow>) =>
    setDays((current) => current.map((day, i) => (i === weekday ? { ...day, ...change } : day)));

  async function save(event: FormEvent) {
    event.preventDefault();
    if (days.some((day) => dayError(day))) {
      setError("Fix the marked days first.");
      return;
    }
    const hours: WorkingHours[] = days.flatMap((day, weekday) =>
      day.open ? [{ weekday, opens_at: day.opensAt, closes_at: day.closesAt }] : [],
    );
    setBusy(true);
    setError(null);
    try {
      onSaved(await ownProfileApi.setHours(profile.garage_id, hours));
      toast({ title: "Working hours saved" });
    } catch (err) {
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Working hours">
      <form onSubmit={(e) => void save(e)} className="grid gap-4" noValidate>
        <p className="text-sm text-slate-600">Baku time. Customers see whether you are open now.</p>
        <fieldset disabled={!profile.can_edit} className="grid gap-3">
          <legend className="sr-only">Working hours</legend>
          {WEEKDAYS.map((label, weekday) => {
            const day = days[weekday] ?? { open: false, opensAt: "", closesAt: "" };
            const problem = dayError(day);
            return (
              <div key={label} className="grid gap-1">
                <div className="flex flex-wrap items-center gap-3">
                  <label className="flex w-36 items-center gap-2 font-medium">
                    <input
                      type="checkbox"
                      checked={day.open}
                      onChange={(e) => update(weekday, { open: e.target.checked })}
                    />
                    {label}
                  </label>
                  {day.open ? (
                    <span className="flex items-center gap-2">
                      <input
                        type="time"
                        aria-label={`${label} opens`}
                        aria-invalid={problem ? true : undefined}
                        className="h-10 rounded-md border border-slate-300 px-2"
                        value={day.opensAt}
                        onChange={(e) => update(weekday, { opensAt: e.target.value })}
                      />
                      <span aria-hidden="true">–</span>
                      <input
                        type="time"
                        aria-label={`${label} closes`}
                        aria-invalid={problem ? true : undefined}
                        className="h-10 rounded-md border border-slate-300 px-2"
                        value={day.closesAt}
                        onChange={(e) => update(weekday, { closesAt: e.target.value })}
                      />
                    </span>
                  ) : (
                    <span className="text-sm text-slate-500">Closed</span>
                  )}
                </div>
                {problem ? <p className="text-sm text-red-700">{problem}</p> : null}
              </div>
            );
          })}
        </fieldset>
        <FormError message={error} />
        {profile.can_edit ? (
          <div>
            <Button type="submit" disabled={busy}>
              {busy ? "Saving…" : "Save working hours"}
            </Button>
          </div>
        ) : null}
      </form>
    </Card>
  );
}

function ServicesCard({ profile, onSaved }: CardProps) {
  const categories = useResource("service-categories", (signal) => garagesApi.categories({ signal }));
  return (
    <Card title="Services and starting prices">
      <Loaded resource={categories}>
        {(list) => <ServicesForm profile={profile} onSaved={onSaved} categories={list} />}
      </Loaded>
    </Card>
  );
}

function ServicesForm({ profile, onSaved, categories }: CardProps & { categories: ServiceCategory[] }) {
  const toast = useToast();
  const [chosen, setChosen] = useState<Map<string, string>>(
    () => new Map(profile.services.map((s) => [s.category.code, s.starting_price?.amount.replace(/\.00$/, "") ?? ""])),
  );
  const [radius, setRadius] = useState(String(profile.service_radius_km));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const priceError = (price: string) => {
    const text = price.trim().replace(",", ".");
    if (!text) return null;
    return PRICE.test(text) && Number(text) <= PRICE_MAX ? null : "Enter an amount such as 25 or 25.50 (at most 100 000).";
  };
  const radiusValue = Number(radius.replace(",", "."));
  const radiusError =
    !radius.trim() || !Number.isFinite(radiusValue) || radiusValue <= 0 || radiusValue > 500
      ? "Enter a distance between 0 and 500 km."
      : null;

  function toggle(code: string, on: boolean) {
    setChosen((current) => {
      const next = new Map(current);
      if (on) next.set(code, "");
      else next.delete(code);
      return next;
    });
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (radiusError || [...chosen.values()].some((price) => priceError(price))) {
      setError("Fix the marked fields first.");
      return;
    }
    const services: ServiceChoice[] = categories
      .filter((c) => chosen.has(c.code))
      .map((c) => {
        const price = (chosen.get(c.code) ?? "").trim().replace(",", ".");
        return { category_code: c.code, starting_price: price || null };
      });
    setBusy(true);
    setError(null);
    try {
      onSaved(await ownProfileApi.setServices(profile.garage_id, services, radiusValue));
      toast({ title: "Services saved", description: "New requests follow these services and radius." });
    } catch (err) {
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void save(e)} className="grid gap-4" noValidate>
      <p className="text-sm text-slate-600">
        You receive requests for the services you tick, from customers within your service radius. The starting
        price is the lowest you usually charge; leave it empty to show &quot;price on request&quot;.
      </p>
      <fieldset disabled={!profile.can_edit} className="grid gap-3">
        <legend className="sr-only">Services</legend>
        {categories.map((c) => {
          const on = chosen.has(c.code);
          const price = chosen.get(c.code) ?? "";
          const problem = on ? priceError(price) : null;
          return (
            <div key={c.code} className="grid gap-1">
              <div className="flex flex-wrap items-center gap-3">
                <label className="flex min-w-52 flex-1 items-center gap-2">
                  <input type="checkbox" checked={on} onChange={(e) => toggle(c.code, e.target.checked)} />
                  {c.name_en}
                </label>
                {on ? (
                  <span className="flex items-center gap-2 text-sm">
                    from
                    <input
                      aria-label={`${c.name_en} starting price (AZN)`}
                      aria-invalid={problem ? true : undefined}
                      inputMode="decimal"
                      placeholder="On request"
                      className="h-10 w-28 rounded-md border border-slate-300 px-2"
                      value={price}
                      onChange={(e) => setChosen((current) => new Map(current).set(c.code, e.target.value))}
                    />
                    AZN
                  </span>
                ) : null}
              </div>
              {problem ? <p className="text-sm text-red-700">{problem}</p> : null}
            </div>
          );
        })}
        <div className="max-w-48">
          <FormField
            label="Service radius (km)"
            inputMode="decimal"
            value={radius}
            onChange={(e) => setRadius(e.target.value)}
            error={radiusError}
          />
        </div>
      </fieldset>
      <FormError message={error} />
      {profile.can_edit ? (
        <div>
          <Button type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save services"}
          </Button>
        </div>
      ) : null}
    </form>
  );
}
