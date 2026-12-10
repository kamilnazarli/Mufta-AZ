/**
 * Azerbaijan map settings shared by every map and location feature
 * (owner decision, 2026-12-10). Must match backend/app/core/geo.py.
 *
 * The bounds are a rough rectangle, not the real border: it also covers
 * small border areas of neighbouring countries (including Tbilisi). The
 * server applies the same check and has the final say.
 */

export type LatLon = { lat: number; lon: number };

/** Baku city centre: where maps open. */
export const BAKU: LatLon = { lat: 40.4093, lon: 49.8671 };
export const DEFAULT_ZOOM = 11;
/** Below this zoom you would see neighbouring countries more than Azerbaijan. */
export const MIN_ZOOM = 7;

export const AZ_BOUNDS = { south: 38.3, north: 42.0, west: 44.7, east: 50.9 } as const;

/** [[south, west], [north, east]], for Leaflet's maxBounds. */
export const AZ_LEAFLET_BOUNDS: [[number, number], [number, number]] = [
  [AZ_BOUNDS.south, AZ_BOUNDS.west],
  [AZ_BOUNDS.north, AZ_BOUNDS.east],
];

export function inAzerbaijan({ lat, lon }: LatLon): boolean {
  return (
    lat >= AZ_BOUNDS.south && lat <= AZ_BOUNDS.north && lon >= AZ_BOUNDS.west && lon <= AZ_BOUNDS.east
  );
}

/**
 * OpenStreetMap's standard tiles (local place names). Their usage policy
 * suits development and light use; heavy production traffic needs a tile
 * provider decision before launch.
 */
export const OSM_TILES = {
  url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  maxZoom: 19,
} as const;

/** OpenStreetMap directions to a point (the approved map provider). */
export function directionsUrl({ lat, lon }: LatLon): string {
  // route=<from>;<to>; an empty "from" lets the visitor fill in their start.
  return `https://www.openstreetmap.org/directions?route=%3B${lat}%2C${lon}#map=15/${lat}/${lon}`;
}
