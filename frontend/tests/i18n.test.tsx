import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import az from "@/i18n/az.json";
import en from "@/i18n/en.json";
import { i18n } from "@/i18n";
import { formatDate, formatLongDate } from "@/features/garages/format";
import { formatListTime } from "@/features/messages/chatFormat";
import { formatDateTime } from "@/features/repairs/format";

import { callsTo, fakeApi, json, renderApp, USER } from "./fakeApi";

const AZ: Record<string, string> = az;
const EN: Record<string, string> = en;

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === "ui" && dir.endsWith("components") ? [] : sourceFiles(path);
    return /\.(ts|tsx)$/.test(name) ? [path] : [];
  });
}

/** Every string passed to t() or marked with N_(). */
function translatedStrings(): Map<string, string> {
  const found = new Map<string, string>();
  const call = /(?:^|[^\w$])(?:t|N_)\(\s*("(?:[^"\\]|\\.)*")/g;
  for (const file of sourceFiles(join(__dirname, "../src"))) {
    const text = readFileSync(file, "utf8");
    for (const match of text.matchAll(call)) found.set(JSON.parse(match[1] ?? '""') as string, file);
  }
  return found;
}

const placeholders = (text: string) => [...text.matchAll(/\{\{(\w+)\}\}/g)].map((m) => m[1]).sort();

describe("translations", () => {
  const strings = translatedStrings();

  it("finds the marked strings", () => {
    expect(strings.size).toBeGreaterThan(50);
  });

  it("has Azerbaijani for every string", () => {
    const missing = [...strings.keys()].filter((key) => !(key in AZ) && !(`${key}_other` in AZ));
    expect(missing).toEqual([]);
  });

  it("keeps the same placeholders", () => {
    const wrong = Object.entries(AZ).filter(([key, value]) => {
      const base = key.replace(/_(one|other)$/, "");
      return placeholders(base).join() !== placeholders(value).join();
    });
    expect(wrong).toEqual([]);
  });

  it("has an English form for every plural", () => {
    for (const key of Object.keys(AZ).filter((k) => k.endsWith("_other"))) {
      expect(EN, key).toHaveProperty(key);
    }
  });

  it("calls t() with plain strings, not template literals", () => {
    const offenders = sourceFiles(join(__dirname, "../src")).filter((file) => /(?:^|[^\w$])t\(\s*`/.test(readFileSync(file, "utf8")));
    expect(offenders).toEqual([]);
  });
});

describe("language", () => {
  it("shows Azerbaijani when chosen and remembers it", async () => {
    fakeApi({});
    renderApp("/login");
    fireEvent.click((await screen.findAllByRole("button", { name: "Azərbaycanca" }))[0]!);
    expect(await screen.findByRole("heading", { level: 1, name: "Daxil ol" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("az");
    expect(window.localStorage.getItem("mufta.language")).toBe("az");
  });

  it("follows the logged-in user's saved language and saves a new choice", async () => {
    const api = fakeApi({
      "GET /auth/me": () => json({ ...USER, preferred_language: "az" }),
      "GET /notifications/unread-count": () => json({ unread: 0 }),
      "PATCH /users/me": () => json({ ...USER, preferred_language: "en" }),
    });
    renderApp("/account");
    await waitFor(() => expect(i18n.language).toBe("az"));
    fireEvent.click((await screen.findAllByRole("button", { name: "English" }))[0]!);
    await waitFor(() => expect(callsTo(api, "PATCH", "/users/me")).toHaveLength(1));
    expect(JSON.parse(String(callsTo(api, "PATCH", "/users/me")[0]?.body))).toEqual({ preferred_language: "en" });
    expect(i18n.language).toBe("en");
  });
});

describe("Azerbaijani dates", () => {
  // Chrome has no Azerbaijani month names and would show "2026 M12 19".
  it("writes month and weekday names in Azerbaijani, in Baku time", async () => {
    await i18n.changeLanguage("az");
    try {
      expect(formatDate("2026-12-06T21:30:00Z")).toBe("7 dek 2026");
      expect(formatLongDate("2026-12-19T10:00:00Z")).toBe("19 dekabr 2026");
      expect(formatDateTime("2026-12-14T06:00:00Z")).toBe("B.e., 14 dek, 10:00");
      const now = new Date("2026-12-19T10:00:00Z");
      expect(formatListTime("2026-12-12T10:00:00Z", now)).toBe("12 dek");
      expect(formatListTime("2026-12-19T09:05:00Z", now)).toBe("13:05");
    } finally {
      await i18n.changeLanguage("en");
    }
  });
});
