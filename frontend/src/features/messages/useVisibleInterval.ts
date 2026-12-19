import { useEffect, useRef } from "react";

/** Runs `callback` every `ms` while the browser tab is visible, and once when it becomes visible again. */
export function useVisibleInterval(callback: () => void, ms: number) {
  const latest = useRef(callback);
  useEffect(() => {
    latest.current = callback;
  });
  useEffect(() => {
    const tick = () => {
      if (document.visibilityState !== "hidden") latest.current();
    };
    const timer = window.setInterval(tick, ms);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [ms]);
}
