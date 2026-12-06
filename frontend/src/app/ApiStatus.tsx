import { useEffect, useState } from "react";

import { cn } from "@/lib/utils";
import { apiGet } from "@/shared/api/client";

type Status = "checking" | "online" | "unavailable";

const LABEL: Record<Status, string> = {
  checking: "Checking API…",
  online: "API online",
  unavailable: "API unavailable",
};

const DOT: Record<Status, string> = {
  checking: "bg-slate-400",
  online: "bg-emerald-500",
  unavailable: "bg-red-500",
};

/** Small development indicator showing whether the backend is reachable. */
export function ApiStatus({ className }: { className?: string }) {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    const controller = new AbortController();
    apiGet<{ status: "ok" }>("/health", { signal: controller.signal })
      .then(() => setStatus("online"))
      .catch(() => {
        if (!controller.signal.aborted) setStatus("unavailable");
      });
    return () => controller.abort();
  }, []);

  return (
    <p role="status" className={cn("inline-flex items-center gap-2 text-xs", className)}>
      <span aria-hidden="true" className={cn("size-2 rounded-full", DOT[status])} />
      {LABEL[status]}
    </p>
  );
}
