import { Suspense, lazy, useEffect, useState } from "react";
import type { ReactNode } from "react";
import {
  ArrowLeft,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Globe,
  Mail,
  MapPin,
  Navigation,
  Phone,
  SearchX,
} from "lucide-react";
import { Link, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/accounts/AuthProvider";
import { describeError } from "@/features/accounts/errorMessages";
import { cn } from "@/lib/utils";
import { ApiError } from "@/shared/api/client";
import { directionsUrl } from "@/shared/map/azerbaijan";
import { useUserLocation } from "@/shared/map/LocationProvider";

import { garagesApi } from "./api";
import type { GarageProfile, Photo, WorkingHours } from "./api";
import { MessageButton } from "@/features/messages/MessageButton";
import { WEEKDAYS, bakuWeekday, formatDistance, formatMoney, formatTime, localName } from "./format";
import { DemoBadge, OpenStatus, RatingSummary, SaveButton, VerifiedBadge } from "./parts";
import { QuestionsSection, RatingBreakdown, ReviewsSection } from "./ProfileFeedback";
import { useSavedGarages } from "./useSavedGarages";

const GarageMap = lazy(() => import("./GarageMap"));

/** /garages/:slug: everything a customer needs to choose a garage. */
export function GarageProfilePage() {
  const { t } = useTranslation();
  const { slug = "" } = useParams();
  const profile = useGarageProfile(slug);

  if (profile.status === "loading") return <ProfileSkeleton />;
  if (profile.status === "not_found") return <GarageNotFound />;
  if (profile.status === "error") {
    return (
      <Page>
        <div role="alert" className="flex flex-col items-center gap-3 rounded-2xl border border-red-200 bg-white px-6 py-12 text-center">
          <CircleAlert className="size-8 text-red-500" aria-hidden="true" />
          <p className="font-semibold">{t("This garage could not be loaded")}</p>
          <p className="max-w-md text-sm text-slate-600">{describeError(profile.error).text}</p>
          <Button variant="outline" size="lg" onClick={profile.retry}>
            {t("Try again")}
          </Button>
        </div>
      </Page>
    );
  }
  return <Profile garage={profile.garage} />;
}

type ProfileState =
  | { status: "loading" }
  | { status: "not_found" }
  | { status: "error"; error: unknown; retry: () => void }
  | { status: "ready"; garage: GarageProfile };

function useGarageProfile(slug: string): ProfileState {
  const { origin } = useUserLocation();
  // The location only adds the distance; it is sent, never stored.
  const key = `${slug}|${origin ? `${origin.lat},${origin.lon}` : ""}`;
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<{ key: string; garage: GarageProfile } | null>(null);
  const [failed, setFailed] = useState<{ key: string; error: unknown } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setFailed(null);
    garagesApi
      .profile(slug, origin, { signal: controller.signal })
      .then((garage) => setLoaded({ key, garage }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setFailed({ key, error });
      });
    return () => controller.abort();
    // `key` covers slug and origin.
  }, [key, attempt]);

  if (failed?.key === key) {
    if (failed.error instanceof ApiError && failed.error.status === 404) return { status: "not_found" };
    return { status: "error", error: failed.error, retry: () => setAttempt((n) => n + 1) };
  }
  // Keep showing the garage while only the distance is being refreshed.
  if (loaded && loaded.garage.slug === slug) return { status: "ready", garage: loaded.garage };
  return { status: "loading" };
}

/** Staff of this garage may answer its questions (the server checks too). */
function useCanAnswer(garageSlug: string): boolean {
  const { state } = useAuth();
  const isStaff = state.status === "authenticated" && state.user.role === "GARAGE_STAFF";
  const userId = state.status === "authenticated" ? state.user.id : null;
  const [mine, setMine] = useState<{ userId: string; slugs: Set<string> } | null>(null);

  useEffect(() => {
    if (!isStaff || !userId) return;
    const controller = new AbortController();
    garagesApi
      .myGarages({ signal: controller.signal })
      .then((memberships) => setMine({ userId, slugs: new Set(memberships.map((m) => m.slug)) }))
      .catch(() => {
        // Without the list the Answer buttons stay hidden; nothing else breaks.
      });
    return () => controller.abort();
  }, [isStaff, userId]);

  return Boolean(isStaff && mine && mine.userId === userId && mine.slugs.has(garageSlug));
}

function Profile({ garage }: { garage: GarageProfile }) {
  const { t } = useTranslation();
  const saved = useSavedGarages();
  const canAnswer = useCanAnswer(garage.slug);

  useEffect(() => {
    const previous = document.title;
    document.title = `${garage.name} | Mufta.az`;
    return () => {
      document.title = previous;
    };
  }, [garage.name]);

  return (
    <Page>
      {garage.is_demo ? (
        <p className="mb-5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <strong>{t("Demo garage.")}</strong> {t("This garage is fictional and is shown for testing. Its name, address, phone, prices and reviews are made up, and the photos are generic stock photos.")}
        </p>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Gallery photos={garage.photos} garageName={garage.name} />

        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-2">
            {garage.is_demo ? <DemoBadge /> : null}
            {garage.is_verified ? <VerifiedBadge /> : null}
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 md:text-4xl">{garage.name}</h1>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <RatingSummary rating={garage.rating} />
            <OpenStatus isOpen={garage.is_open_now} />
          </div>
          <p className="flex items-start gap-2 text-slate-700">
            <MapPin className="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden="true" />
            <span>
              {fullAddress(garage)}
              {garage.distance_km !== null ? (
                <span className="ml-2 font-medium text-sky-700">{t("{{distance}} away", { distance: formatDistance(garage.distance_km) })}</span>
              ) : null}
            </span>
          </p>
          {garage.starting_price ? (
            <p className="text-slate-700">
              {t("Services from")} <strong className="text-slate-900">{formatMoney(garage.starting_price)}</strong>
            </p>
          ) : null}

          <div className="flex flex-wrap gap-2">
            {garage.phone ? (
              <Button asChild size="lg">
                <a href={`tel:${garage.phone}`}>
                  <Phone aria-hidden="true" data-icon="inline-start" />
                  {t("Call {{phone}}", { phone: formatPhone(garage.phone) })}
                </a>
              </Button>
            ) : null}
            <SaveButton garage={garage} saved={saved} withLabel />
            {garage.is_verified ? (
              <MessageButton target={{ garage_id: garage.id }} size="lg" label={t("Message the garage")} />
            ) : null}
          </div>

          <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4">
            {garage.is_accepting_requests ? (
              <Button asChild size="lg">
                <Link to="/requests/new" aria-describedby="request-service-note">
                  <CalendarClock aria-hidden="true" data-icon="inline-start" />
                  {t("Request service")}
                </Link>
              </Button>
            ) : (
              <Button size="lg" disabled aria-describedby="request-service-note">
                <CalendarClock aria-hidden="true" data-icon="inline-start" />
                {t("Request service")}
              </Button>
            )}
            <p id="request-service-note" className="mt-2 text-sm text-slate-600">
              {garage.is_accepting_requests
                ? t("Describe the problem, choose this and other nearby garages, and compare their offers.")
                : t("This garage is not taking new requests at the moment.")}
            </p>
          </div>
        </div>
      </div>

      <div className="mt-10 grid gap-8 lg:grid-cols-[3fr_2fr]">
        <div className="flex min-w-0 flex-col gap-8">
          {garage.description ? (
            <Section title={t("About")}>
              <p className="whitespace-pre-line text-slate-700">{garage.description}</p>
            </Section>
          ) : null}
          <Section title={t("Services and prices")}>
            <ServicePrices garage={garage} />
          </Section>
          <Section title={t("Ratings and reviews")}>
            <div className="grid gap-6">
              <RatingBreakdown garage={garage} />
              <ReviewsSection garage={garage} />
            </div>
          </Section>
          <Section title={t("Questions and answers")}>
            <QuestionsSection garage={garage} canAnswer={canAnswer} />
          </Section>
        </div>

        <aside className="flex min-w-0 flex-col gap-8" aria-label={t("Opening hours, location and contact")}>
          <Section title={t("Opening hours")}>
            <HoursList hours={garage.working_hours} />
          </Section>
          <Section title={t("Location")}>
            <Location garage={garage} />
          </Section>
          <Section title={t("Contact")}>
            <Contact garage={garage} />
          </Section>
        </aside>
      </div>
    </Page>
  );
}

// ---------------------------------------------------------------- layout

function Page({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="mx-auto max-w-6xl px-5 py-8">
      <Link
        to="/garages"
        className="mb-6 inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        {t("All garages")}
      </Link>
      {children}
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="rounded-2xl border border-slate-200 bg-white p-5 md:p-6">
      <h2 className="mb-4 text-xl font-semibold text-slate-900">{title}</h2>
      {children}
    </section>
  );
}

function ProfileSkeleton() {
  const { t } = useTranslation();
  return (
    <Page>
      <div aria-busy="true" aria-label={t("Loading garage")} className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <div className="aspect-[3/2] animate-pulse rounded-2xl bg-slate-200" />
        <div className="flex flex-col gap-4">
          <div className="h-10 w-3/4 animate-pulse rounded-lg bg-slate-200" />
          <div className="h-5 w-1/2 animate-pulse rounded bg-slate-200" />
          <div className="h-5 w-2/3 animate-pulse rounded bg-slate-200" />
          <div className="h-11 w-48 animate-pulse rounded-lg bg-slate-200" />
        </div>
      </div>
    </Page>
  );
}

function GarageNotFound() {
  const { t } = useTranslation();
  return (
    <Page>
      <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-14 text-center">
        <SearchX className="size-8 text-slate-400" aria-hidden="true" />
        <h1 className="text-2xl font-bold">{t("Garage not found")}</h1>
        <p className="max-w-md text-sm text-slate-600">
          {t("This garage does not exist or is no longer listed on Mufta.az.")}
        </p>
        <Button asChild size="lg">
          <Link to="/garages">{t("Browse garages")}</Link>
        </Button>
      </div>
    </Page>
  );
}

// ---------------------------------------------------------------- sections

function Gallery({ photos, garageName }: { photos: Photo[]; garageName: string }) {
  const { t } = useTranslation();
  const [index, setIndex] = useState(0);
  if (photos.length === 0) {
    return (
      <div className="flex aspect-[3/2] items-center justify-center rounded-2xl bg-slate-100 text-sm text-slate-500">
        {t("No photos yet")}
      </div>
    );
  }
  const current = photos[Math.min(index, photos.length - 1)]!;
  const step = (delta: number) => setIndex((i) => (i + delta + photos.length) % photos.length);

  return (
    <div className="flex flex-col gap-3" role="group" aria-label={t("Photos of {{name}}", { name: garageName })}>
      <div className="relative overflow-hidden rounded-2xl bg-slate-100">
        <img src={current.url} alt={current.alt} className="aspect-[3/2] w-full object-cover" />
        {photos.length > 1 ? (
          <>
            <Button
              variant="outline"
              size="icon-lg"
              className="absolute top-1/2 left-3 -translate-y-1/2 bg-white/90"
              onClick={() => step(-1)}
              aria-label={t("Previous photo")}
            >
              <ChevronLeft aria-hidden="true" />
            </Button>
            <Button
              variant="outline"
              size="icon-lg"
              className="absolute top-1/2 right-3 -translate-y-1/2 bg-white/90"
              onClick={() => step(1)}
              aria-label={t("Next photo")}
            >
              <ChevronRight aria-hidden="true" />
            </Button>
            <span
              aria-live="polite"
              className="absolute right-3 bottom-3 rounded-full bg-slate-900/70 px-2.5 py-1 text-xs font-medium text-white"
            >
              {t("Photo {{number}} of {{count}}", { number: index + 1, count: photos.length })}
            </span>
          </>
        ) : null}
      </div>
      {photos.length > 1 ? (
        <ul className="flex gap-2 overflow-x-auto" aria-label={t("Choose a photo")}>
          {photos.map((photo, i) => (
            <li key={photo.url + i} className="shrink-0">
              <button
                type="button"
                onClick={() => setIndex(i)}
                aria-label={t("Show photo {{number}}: {{description}}", { number: i + 1, description: photo.alt })}
                aria-pressed={i === index}
                className={cn(
                  "block overflow-hidden rounded-lg ring-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-sky-500",
                  i === index ? "ring-2 ring-sky-600" : "opacity-70 hover:opacity-100",
                )}
              >
                <img src={photo.url} alt="" className="h-16 w-24 object-cover" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function ServicePrices({ garage }: { garage: GarageProfile }) {
  const { t } = useTranslation();
  if (garage.service_prices.length === 0) {
    return <p className="text-sm text-slate-600">{t("This garage has not listed its services yet.")}</p>;
  }
  return (
    <>
      <table className="w-full text-left">
        <caption className="sr-only">{t("Services and starting prices")}</caption>
        <thead>
          <tr className="border-b border-slate-200 text-sm text-slate-500">
            <th scope="col" className="pb-2 font-medium">
              {t("Service")}
            </th>
            <th scope="col" className="pb-2 text-right font-medium">
              {t("Price from")}
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {garage.service_prices.map(({ category, starting_price }) => (
            <tr key={category.id}>
              <th scope="row" className="py-3 font-medium text-slate-900">
                {localName(category)}
              </th>
              <td className="py-3 text-right text-slate-900">
                {starting_price ? formatMoney(starting_price) : <span className="text-slate-500">{t("On request")}</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-xs text-slate-500">
        {t("Starting prices only. The final price depends on your car and what it needs.")}
      </p>
    </>
  );
}

function HoursList({ hours }: { hours: WorkingHours[] }) {
  const { t } = useTranslation();
  if (hours.length === 0) {
    return <p className="text-sm text-slate-600">{t("Hours not listed. Call the garage before visiting.")}</p>;
  }
  const today = bakuWeekday();
  const byDay = new Map(hours.map((slot) => [slot.weekday, slot]));
  return (
    <>
      <ul className="grid gap-1 text-sm">
        {WEEKDAYS.map((day, weekday) => {
          const slot = byDay.get(weekday);
          const isToday = weekday === today;
          return (
            <li
              key={day}
              aria-current={isToday ? "date" : undefined}
              className={cn(
                "flex justify-between rounded-lg px-3 py-1.5",
                isToday ? "bg-sky-50 font-semibold text-slate-900" : "text-slate-700",
              )}
            >
              <span>
                {t(day)}
                {isToday ? <span className="ml-2 text-xs font-medium text-sky-700">{t("Today")}</span> : null}
              </span>
              <span>{slot ? `${formatTime(slot.opens_at)}–${formatTime(slot.closes_at)}` : t("Closed")}</span>
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-xs text-slate-500">{t("Times are Baku time.")}</p>
    </>
  );
}

function Location({ garage }: { garage: GarageProfile }) {
  const { t } = useTranslation();
  const point = { lat: garage.latitude, lon: garage.longitude };
  return (
    <div className="grid gap-3">
      <Suspense fallback={<div className="h-56 animate-pulse rounded-xl bg-slate-100" />}>
        <GarageMap
          garages={[garage]}
          linkToProfiles={false}
          label={t("Map showing {{name}}", { name: garage.name })}
          className="h-56 overflow-hidden rounded-xl"
        />
      </Suspense>
      <p className="text-sm text-slate-700">{fullAddress(garage)}</p>
      <Button asChild variant="outline">
        <a href={directionsUrl(point)} target="_blank" rel="noopener noreferrer">
          <Navigation aria-hidden="true" data-icon="inline-start" />
          {t("Get directions")}
          <span className="sr-only"> {t("(opens OpenStreetMap in a new tab)")}</span>
        </a>
      </Button>
    </div>
  );
}

function Contact({ garage }: { garage: GarageProfile }) {
  const { t } = useTranslation();
  const website = safeWebsite(garage.website);
  const rows = [
    garage.phone && { icon: Phone, href: `tel:${garage.phone}`, text: formatPhone(garage.phone) },
    garage.email && { icon: Mail, href: `mailto:${garage.email}`, text: garage.email },
    website && { icon: Globe, href: website, text: website.replace(/^https?:\/\//, ""), external: true },
  ].filter(Boolean) as { icon: typeof Phone; href: string; text: string; external?: boolean }[];

  return (
    <div className="grid gap-3 text-sm">
      {rows.length === 0 ? <p className="text-slate-600">{t("No public contact details.")}</p> : null}
      <ul className="grid gap-2">
        {rows.map(({ icon: Icon, href, text, external }) => (
          <li key={href}>
            <a
              href={href}
              className="inline-flex items-center gap-2 break-all text-sky-700 hover:underline"
              {...(external ? { target: "_blank", rel: "noopener noreferrer nofollow" } : {})}
            >
              <Icon className="size-4 shrink-0" aria-hidden="true" />
              {text}
            </a>
          </li>
        ))}
      </ul>
      <p className="text-xs text-slate-500">
        {t("These are the garage's business contacts.")}
      </p>
    </div>
  );
}

// ---------------------------------------------------------------- helpers

function fullAddress(garage: GarageProfile): string {
  return [garage.address_line, garage.district, garage.city].filter(Boolean).join(", ");
}

/** "+994501234567" -> "+994 50 123 45 67"; other formats are shown as given. */
export function formatPhone(phone: string): string {
  const match = /^\+994(\d{2})(\d{3})(\d{2})(\d{2})$/.exec(phone);
  return match ? `+994 ${match.slice(1).join(" ")}` : phone;
}

/** Only plain web links: never `javascript:` or other schemes. */
function safeWebsite(url: string | null): string | null {
  return url && /^https?:\/\/[^\s]+$/i.test(url) ? url : null;
}
