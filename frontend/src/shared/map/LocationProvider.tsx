import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { inAzerbaijan } from "./azerbaijan";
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

type LocationContextValue = {
  origin: LatLon | null;
  source: LocationSource | null;
  status: LocationStatus;
  /** Ask the browser for the device location (shows the browser's prompt). */
  locate: () => void;
  /** Use a point picked on the map. Returns false if it is outside Azerbaijan. */
  pick: (point: LatLon) => boolean;
  clear: () => void;
};

const LocationContext = createContext<LocationContextValue | null>(null);

export function LocationProvider({ children }: { children: ReactNode }) {
  const [origin, setOrigin] = useState<LatLon | null>(null);
  const [source, setSource] = useState<LocationSource | null>(null);
  const [status, setStatus] = useState<LocationStatus>("none");

  const locate = useCallback(() => {
    if (!("geolocation" in navigator)) {
      setStatus("unavailable");
      return;
    }
    setStatus("locating");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const point = { lat: position.coords.latitude, lon: position.coords.longitude };
        if (!inAzerbaijan(point)) {
          setStatus("outside_azerbaijan");
          return;
        }
        setOrigin(point);
        setSource("device");
        setStatus("set");
      },
      (error) => setStatus(error.code === error.PERMISSION_DENIED ? "denied" : "unavailable"),
      // Street-level accuracy is plenty for distances; no need for GPS precision.
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 5 * 60_000 },
    );
  }, []);

  const pick = useCallback((point: LatLon) => {
    if (!inAzerbaijan(point)) {
      setStatus("outside_azerbaijan");
      return false;
    }
    setOrigin(point);
    setSource("map");
    setStatus("set");
    return true;
  }, []);

  const clear = useCallback(() => {
    setOrigin(null);
    setSource(null);
    setStatus("none");
  }, []);

  const value = useMemo(
    () => ({ origin, source, status, locate, pick, clear }),
    [origin, source, status, locate, pick, clear],
  );
  return <LocationContext value={value}>{children}</LocationContext>;
}

export function useUserLocation(): LocationContextValue {
  const context = useContext(LocationContext);
  if (!context) throw new Error("useUserLocation must be used inside <LocationProvider>");
  return context;
}
