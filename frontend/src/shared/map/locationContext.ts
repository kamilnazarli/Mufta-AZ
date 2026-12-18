import { createContext, useContext } from "react";

import type { LatLon } from "./azerbaijan";

/**
 * The visitor's location, used only to show distances and sort by them.
 *
 * Privacy: kept in memory for this tab only. It is never stored (no
 * cookies, localStorage or URL) and is sent to the API only as lat/lon on
 * the requests that compute distances. Reloading the page forgets it.
 */
export type LocationStatus =
  | "none"
  | "locating"
  | "set"
  | "denied"
  | "unavailable"
  | "outside_azerbaijan";

export type LocationSource = "device" | "map";

export type LocationContextValue = {
  origin: LatLon | null;
  source: LocationSource | null;
  status: LocationStatus;
  /** Ask the browser for the device location (shows the browser's prompt). */
  locate: () => void;
  /** Use a point picked on the map. Returns false if it is outside Azerbaijan. */
  pick: (point: LatLon) => boolean;
  clear: () => void;
};

export const LocationContext = createContext<LocationContextValue | null>(null);

export function useUserLocation(): LocationContextValue {
  const context = useContext(LocationContext);
  if (!context) throw new Error("useUserLocation must be used inside <LocationProvider>");
  return context;
}
