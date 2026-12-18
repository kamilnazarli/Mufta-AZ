import { i18n } from "@/i18n";
import { bakuFormat } from "@/features/garages/format";

/** "Mon 14 Dec, 10:00" in Baku time. */
export function formatDateTime(iso: string): string {
  return bakuFormat({ weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}

export function formatHours(hours: number): string {
  const days = hours / 24;
  if (hours < 24 || !Number.isInteger(days)) return i18n.t("{{count}} h", { count: hours });
  return i18n.t("{{count}} days", { count: days });
}
