import "leaflet/dist/leaflet.css";

import { useEffect, useMemo } from "react";
import L from "leaflet";
import { MapContainer, Marker, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import {
  AZ_LEAFLET_BOUNDS,
  BAKU,
  DEFAULT_ZOOM,
  MIN_ZOOM,
  OSM_TILES,
} from "@/shared/map/azerbaijan";
import type { LatLon } from "@/shared/map/azerbaijan";

import { formatMoney, formatRating } from "./format";

export type MapGarage = {
  id: string;
  slug: string;
  name: string;
  latitude: number;
  longitude: number;
  is_demo: boolean;
  rating: { average: number | null; count: number };
  starting_price: { amount: string; currency: "AZN" } | null;
};

type Props = {
  garages: readonly MapGarage[];
  origin?: LatLon | null;
  /** When set, a click on the map picks the visitor's location. */
  onPick?: (point: LatLon) => void;
  /** Link each marker's popup to the garage profile (off on the profile itself). */
  linkToProfiles?: boolean;
  className?: string;
  label: string;
};

// CSS pins: no image files to bundle, and they follow the brand colours.
const garageIcon = L.divIcon({
  className: "mufta-pin",
  html: '<span class="mufta-pin__dot"></span>',
  iconSize: [28, 28],
  iconAnchor: [14, 28],
  popupAnchor: [0, -26],
});
const originIcon = L.divIcon({
  className: "mufta-origin",
  html: '<span class="mufta-origin__dot"></span>',
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

/** A map of Azerbaijan (OpenStreetMap) with garage markers. Loaded on demand. */
export default function GarageMap({
  garages,
  origin = null,
  onPick,
  linkToProfiles = true,
  className,
  label,
}: Props) {
  const { t } = useTranslation();
  return (
    // isolate: Leaflet's panes use z-index 400+, which must stay below the sticky header.
    <div role="region" aria-label={label} className={`relative isolate ${className ?? ""}`}>
      <MapContainer
        center={[BAKU.lat, BAKU.lon]}
        zoom={DEFAULT_ZOOM}
        minZoom={MIN_ZOOM}
        maxBounds={AZ_LEAFLET_BOUNDS}
        maxBoundsViscosity={1}
        scrollWheelZoom={false}
        className={`size-full ${onPick ? "cursor-crosshair" : ""}`}
      >
        <TileLayer url={OSM_TILES.url} attribution={OSM_TILES.attribution} maxZoom={OSM_TILES.maxZoom} />
        <FitToMarkers garages={garages} origin={origin} />
        {onPick ? <PickOnClick onPick={onPick} /> : null}
        {garages.map((garage) => (
          <Marker
            key={garage.id}
            position={[garage.latitude, garage.longitude]}
            icon={garageIcon}
            title={garage.name}
            alt={garage.name}
          >
            <Popup>
              <div className="grid gap-1 text-sm">
                <strong className="text-base">{garage.name}</strong>
                {garage.is_demo ? <span className="text-xs text-amber-800">{t("Demo garage (fictional)")}</span> : null}
                <span>
                  {garage.rating.average !== null
                    ? `★ ${formatRating(garage.rating.average)} (${garage.rating.count})`
                    : t("No reviews yet")}
                  {garage.starting_price ? ` · from ${formatMoney(garage.starting_price)}` : ""}
                </span>
                {linkToProfiles ? <Link to={`/garages/${garage.slug}`}>{t("View garage")}</Link> : null}
              </div>
            </Popup>
          </Marker>
        ))}
        {origin ? (
          <Marker position={[origin.lat, origin.lon]} icon={originIcon} title={t("Your location")} alt={t("Your location")} />
        ) : null}
      </MapContainer>
    </div>
  );
}

/** Show all markers (and the visitor) when they change; Baku when there are none. */
function FitToMarkers({ garages, origin }: { garages: readonly MapGarage[]; origin: LatLon | null }) {
  const map = useMap();
  const key = useMemo(
    () =>
      [...garages.map((g) => `${g.latitude},${g.longitude}`), origin ? `${origin.lat},${origin.lon}` : ""].join(
        ";",
      ),
    [garages, origin],
  );

  useEffect(() => {
    const points: [number, number][] = garages.map((g) => [g.latitude, g.longitude]);
    if (origin) points.push([origin.lat, origin.lon]);
    if (points.length === 0) {
      map.setView([BAKU.lat, BAKU.lon], DEFAULT_ZOOM);
    } else if (points.length === 1) {
      map.setView(points[0] as [number, number], 15);
    } else {
      map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 15 });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- Depends on `key` (the positions), not the arrays: those are new on every fetch.
  }, [map, key]);

  return null;
}

function PickOnClick({ onPick }: { onPick: (point: LatLon) => void }) {
  useMapEvents({
    click(event) {
      onPick({ lat: event.latlng.lat, lon: event.latlng.lng });
    },
  });
  return null;
}
