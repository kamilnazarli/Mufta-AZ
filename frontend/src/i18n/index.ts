/**
 * Azerbaijani (default) and English (DESIGN.md §12).
 *
 * The English text is the key: `t("Log in")` shows "Log in" in English and
 * the entry from az.json in Azerbaijani. en.json only holds plural forms.
 * Strings kept in constants are marked with `N_()` and translated where
 * they are shown. tests/i18n.test.ts fails when a marked string has no
 * Azerbaijani translation.
 */
import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import az from "./az.json";
import en from "./en.json";

export type Language = "az" | "en";
export const LANGUAGES: readonly Language[] = ["az", "en"];

/** Remembers a visitor's choice on this device; not a credential. */
const STORAGE_KEY = "mufta.language";

function isLanguage(value: unknown): value is Language {
  return value === "az" || value === "en";
}

/** The saved choice, then the browser's languages, then Azerbaijani. */
export function initialLanguage(): Language {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (isLanguage(saved)) return saved;
  } catch {
    // Storage can be blocked; fall through to the browser's languages.
  }
  for (const tag of navigator.languages ?? [navigator.language]) {
    const base = tag.toLowerCase().split("-")[0];
    if (isLanguage(base)) return base;
  }
  return "az";
}

/** Marks a string for translation without translating it yet. */
export function N_<T extends string>(text: T): T {
  return text;
}

void i18n.use(initReactI18next).init({
  resources: { az: { translation: az }, en: { translation: en } },
  lng: initialLanguage(),
  fallbackLng: "en",
  // English sentences are keys: they contain dots and colons.
  keySeparator: false,
  nsSeparator: false,
  interpolation: { escapeValue: false },
  returnEmptyString: false,
});

function applyToDocument(language: string) {
  document.documentElement.lang = language;
}
applyToDocument(i18n.language);
i18n.on("languageChanged", applyToDocument);

/** Switches the interface language and remembers it on this device. */
export function setLanguage(language: Language): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, language);
  } catch {
    // The choice then lasts until the page is reloaded.
  }
  if (i18n.language !== language) void i18n.changeLanguage(language);
}

export function currentLanguage(): Language {
  return isLanguage(i18n.language) ? i18n.language : "az";
}

/** Locale for dates and numbers. */
export function locale(): string {
  return currentLanguage() === "az" ? "az-Latn-AZ" : "en-GB";
}

export { i18n };
