import { i18n } from "@/i18n";
import { bakuFormat } from "@/features/garages/format";

import type { Conversation } from "./api";

const dayFormat = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Baku", year: "numeric", month: "2-digit", day: "2-digit" });

/** The Baku calendar day of a time, as "2026-12-19". */
export function bakuDay(date: Date | string): string {
  return dayFormat.format(typeof date === "string" ? new Date(date) : date);
}

function yesterday(now: Date): string {
  return bakuDay(new Date(now.getTime() - 24 * 60 * 60 * 1000));
}

/** "14:05" in Baku time. */
export function formatClock(iso: string): string {
  return bakuFormat({ hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(iso));
}

/** For the chat list: "14:05" today, "Yesterday", then "12 Dec". */
export function formatListTime(iso: string, now = new Date()): string {
  const day = bakuDay(iso);
  if (day === bakuDay(now)) return formatClock(iso);
  if (day === yesterday(now)) return i18n.t("Yesterday");
  return bakuFormat({ day: "numeric", month: "short" }).format(new Date(iso));
}

/** For the separators between days in a chat: "Today", "Yesterday", "12 December 2026". */
export function formatDayHeading(iso: string, now = new Date()): string {
  const day = bakuDay(iso);
  if (day === bakuDay(now)) return i18n.t("Today");
  if (day === yesterday(now)) return i18n.t("Yesterday");
  return bakuFormat({ day: "numeric", month: "long", year: "numeric" }).format(new Date(iso));
}

/** Up to two initials for an avatar: "Usta Servis" → "US". */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const letters = words.length > 1 ? [words[0], words[words.length - 1]] : [words[0] ?? "?"];
  return letters
    .map((word) => Array.from(word ?? "")[0] ?? "")
    .join("")
    .toLocaleUpperCase();
}

const AVATAR_COLORS = [
  "bg-sky-100 text-sky-800",
  "bg-emerald-100 text-emerald-800",
  "bg-amber-100 text-amber-800",
  "bg-violet-100 text-violet-800",
  "bg-rose-100 text-rose-800",
  "bg-teal-100 text-teal-800",
];

/** A steady colour per name, so a contact keeps the same avatar. */
export function avatarColor(name: string): string {
  let hash = 0;
  for (const char of name) hash = (hash * 31 + (char.codePointAt(0) ?? 0)) >>> 0;
  return AVATAR_COLORS[hash % AVATAR_COLORS.length] ?? AVATAR_COLORS[0]!;
}

/** "Driver → Garage" when you answer for a garage, else the other side's name. */
export function conversationTitle(c: Conversation): string {
  return c.as_garage ? `${c.counterpart.name} → ${c.as_garage}` : c.counterpart.name;
}
