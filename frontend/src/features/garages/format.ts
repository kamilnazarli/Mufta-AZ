import type { Money } from "./api";

/** No-break space: keeps "25 AZN" and "1 200" on one line. */
const NBSP = String.fromCharCode(160);

/** "25.00" -> "25 AZN"; "25.50" -> "25.50 AZN". Formats the string; no float maths. */
export function formatMoney(money: Money): string {
  const [whole = "0", minor = "00"] = money.amount.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  const amount = minor === "00" ? grouped : `${grouped}.${minor}`;
  return `${amount}${NBSP}AZN`;
}

export function formatDistance(km: number): string {
  if (km < 1) return `${Math.round(km * 1000)} m`;
  return `${km < 10 ? km.toFixed(1) : Math.round(km)} km`;
}

export function formatRating(average: number): string {
  return average.toFixed(1);
}

export function pluralize(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

/** Monday first, matching the API's weekday numbers (0 = Monday). */
export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] as const;

/** Baku is UTC+4 all year (no daylight saving). */
const BAKU_OFFSET_MS = 4 * 60 * 60 * 1000;

/** Today's weekday in Baku, 0 = Monday. Garage hours are in Baku time. */
export function bakuWeekday(now: Date = new Date()): number {
  const sundayFirst = new Date(now.getTime() + BAKU_OFFSET_MS).getUTCDay();
  return (sundayFirst + 6) % 7;
}

/** "09:00:00" -> "09:00". */
export function formatTime(value: string): string {
  return value.slice(0, 5);
}

const DATE_FORMAT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Asia/Baku",
});

/** "2026-12-06T20:08:01Z" -> "7 Dec 2026" (the date in Baku). */
export function formatDate(iso: string): string {
  return DATE_FORMAT.format(new Date(iso));
}
