import { currentLanguage, locale, N_ } from "@/i18n";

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

/** Monday first, matching the API's weekday numbers (0 = Monday). */
export const WEEKDAYS = [
  N_("Monday"),
  N_("Tuesday"),
  N_("Wednesday"),
  N_("Thursday"),
  N_("Friday"),
  N_("Saturday"),
  N_("Sunday"),
] as const;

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

type DateFormatter = { format: (date: Date) => string };

const formatters = new Map<string, DateFormatter>();

// Chrome has no Azerbaijani date names and shows "M12 19", so they are written out here.
const AZ_MONTHS_LONG = [
  "yanvar", "fevral", "mart", "aprel", "may", "iyun",
  "iyul", "avqust", "sentyabr", "oktyabr", "noyabr", "dekabr",
];
const AZ_MONTHS_SHORT = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avq", "sen", "okt", "noy", "dek"];
const AZ_WEEKDAYS: Record<string, string> = {
  Mon: "B.e.", Tue: "Ç.a.", Wed: "Ç.", Thu: "C.a.", Fri: "C.", Sat: "Ş.", Sun: "B.",
};

/** "B.e., 14 dek 2026, 10:00", with only the parts asked for. */
function azerbaijaniFormat(options: Intl.DateTimeFormatOptions): DateFormatter {
  const months = options.month === "long" ? AZ_MONTHS_LONG : AZ_MONTHS_SHORT;
  // English parts are in every browser; only the names are replaced.
  const english = new Intl.DateTimeFormat("en-GB", {
    ...options,
    ...(options.month ? { month: "numeric" } : {}),
    ...(options.weekday ? { weekday: "short" } : {}),
    timeZone: "Asia/Baku",
  });
  return {
    format(date) {
      const parts = Object.fromEntries(english.formatToParts(date).map((p) => [p.type, p.value]));
      const weekday = parts.weekday ? AZ_WEEKDAYS[parts.weekday] : undefined;
      const month = parts.month ? months[Number(parts.month) - 1] : undefined;
      const day = [parts.day && Number(parts.day), month, parts.year].filter(Boolean).join(" ");
      const time = parts.hour ? `${parts.hour}:${parts.minute}` : undefined;
      return [weekday, day, time].filter(Boolean).join(", ");
    },
  };
}

/** Date (and time) formats in the interface language, always in Baku time. */
export function bakuFormat(options: Intl.DateTimeFormatOptions): DateFormatter {
  const tag = locale();
  const key = `${tag}|${JSON.stringify(options)}`;
  let formatter = formatters.get(key);
  if (!formatter) {
    formatter =
      currentLanguage() === "az"
        ? azerbaijaniFormat(options)
        : new Intl.DateTimeFormat(tag, { ...options, timeZone: "Asia/Baku" });
    formatters.set(key, formatter);
  }
  return formatter;
}

/** "2026-12-06T20:08:01Z" -> "7 Dec 2026" / "7 dek 2026" (the date in Baku). */
export function formatDate(iso: string): string {
  return bakuFormat({ day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
}

/** "7 December 2026" / "7 dekabr 2026". */
export function formatLongDate(iso: string): string {
  return bakuFormat({ day: "numeric", month: "long", year: "numeric" }).format(new Date(iso));
}

/** A service category's name in the interface language. */
export function localName(item: { name_en: string; name_az: string }): string {
  return currentLanguage() === "az" ? item.name_az : item.name_en;
}

/** "+994501234567" -> "+994 50 123 45 67"; other formats are shown as given. */
export function formatPhone(phone: string): string {
  const match = /^\+994(\d{2})(\d{3})(\d{2})(\d{2})$/.exec(phone);
  return match ? `+994 ${match.slice(1).join(" ")}` : phone;
}
