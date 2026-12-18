import { useCallback, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { inAzerbaijan } from "./azerbaijan";
import type { LatLon } from "./azerbaijan";
import { LocationContext } from "./locationContext";
import type { LocationSource, LocationStatus } from "./locationContext";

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
