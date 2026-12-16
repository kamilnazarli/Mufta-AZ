import { MapPin, Navigation, Phone } from "lucide-react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";

import type { GarageCard as Garage } from "./api";
import { formatDistance, formatMoney, localName } from "./format";
import { DemoBadge, OpenStatus, RatingSummary, SaveButton, VerifiedBadge } from "./parts";
import type { SavedGarages } from "./useSavedGarages";

const MAX_SERVICES = 4;

export function GarageCard({ garage, saved }: { garage: Garage; saved: SavedGarages }) {
  const { t } = useTranslation();
  const headingId = `garage-${garage.id}`;
  const services = garage.services.slice(0, MAX_SERVICES);
  const moreServices = garage.services.length - services.length;

  return (
    <article
      aria-labelledby={headingId}
      className="group flex w-full flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition-shadow hover:shadow-md"
    >
      <div className="relative aspect-[16/9] bg-slate-100">
        {garage.cover_photo ? (
          <img
            src={garage.cover_photo.url}
            alt={garage.cover_photo.alt}
            loading="lazy"
            className="size-full object-cover"
          />
        ) : (
          <div className="grid size-full place-items-center text-sm text-slate-400">{t("No photo")}</div>
        )}
        <div className="absolute bottom-3 left-3 flex gap-1.5">
          {garage.is_demo ? <DemoBadge /> : null}
          {garage.is_verified ? <VerifiedBadge /> : null}
        </div>
        <SaveButton
          garage={garage}
          saved={saved}
          className="absolute top-3 right-3 border-0 bg-white/95 shadow-sm hover:bg-white"
        />
      </div>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <div>
          <h3 id={headingId} className="text-lg leading-snug font-semibold">
            <Link
              to={`/garages/${garage.slug}`}
              className="rounded-sm hover:text-sky-800 focus-visible:underline"
            >
              {garage.name}
            </Link>
          </h3>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
            <RatingSummary rating={garage.rating} />
            <OpenStatus isOpen={garage.is_open_now} />
          </div>
        </div>

        <p className="flex gap-1.5 text-sm text-slate-600">
          <MapPin className="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden="true" />
          <span>
            {garage.address_line}
            {garage.district ? `, ${garage.district}` : ""}, {garage.city}
            {garage.distance_km !== null ? (
              <span className="ml-1.5 inline-flex items-center gap-0.5 font-medium whitespace-nowrap text-sky-800">
                <Navigation className="size-3" aria-hidden="true" />
                {formatDistance(garage.distance_km)}
                <span className="sr-only"> {t("away")}</span>
              </span>
            ) : null}
          </span>
        </p>

        {services.length ? (
          <ul aria-label={t("Services")} className="flex flex-wrap gap-1.5">
            {services.map((service) => (
              <li
                key={service.code}
                className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700"
              >
                {localName(service)}
              </li>
            ))}
            {moreServices > 0 ? (
              <li className="rounded-full px-1 py-0.5 text-xs text-slate-500">{t("+{{count}} more", { count: moreServices })}</li>
            ) : null}
          </ul>
        ) : null}

        <div className="mt-auto flex items-end justify-between gap-3 border-t border-slate-100 pt-3">
          <div>
            {garage.starting_price ? (
              <>
                <p className="text-xs text-slate-500">{t("From")}</p>
                <p className="text-lg font-bold text-slate-900">
                  {formatMoney(garage.starting_price)}
                </p>
              </>
            ) : (
              <p className="text-sm text-slate-500">{t("Price on request")}</p>
            )}
          </div>
          <div className="flex gap-2">
            {garage.phone ? (
              <Button asChild variant="outline" size="icon-lg">
                <a href={`tel:${garage.phone}`} aria-label={`Call ${garage.name}`}>
                  <Phone aria-hidden="true" />
                </a>
              </Button>
            ) : null}
            <Button asChild size="lg">
              <Link to={`/garages/${garage.slug}`} aria-label={`View ${garage.name}`}>
                {t("View")}
              </Link>
            </Button>
          </div>
        </div>
      </div>
    </article>
  );
}

export function GarageCardSkeleton() {
  return (
    <div aria-hidden="true" className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <div className="aspect-[16/9] animate-pulse bg-slate-100" />
      <div className="grid gap-3 p-4">
        <div className="h-5 w-2/3 animate-pulse rounded bg-slate-100" />
        <div className="h-4 w-1/2 animate-pulse rounded bg-slate-100" />
        <div className="h-4 w-5/6 animate-pulse rounded bg-slate-100" />
        <div className="mt-2 h-9 w-full animate-pulse rounded bg-slate-100" />
      </div>
    </div>
  );
}
