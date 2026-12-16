import { useTranslation } from "react-i18next";

import { accountsApi } from "@/features/accounts/api";
import { useAuth } from "@/features/accounts/AuthProvider";
import { currentLanguage, LANGUAGES, setLanguage } from "@/i18n";
import type { Language } from "@/i18n";
import { cn } from "@/lib/utils";

const NAMES: Record<Language, string> = { az: "Azərbaycanca", en: "English" };

/**
 * AZ | EN. A visitor's choice is kept on this device; a logged-in user's is
 * also saved to their account so it follows them to other devices.
 */
export function LanguageSwitcher({ tone = "dark" }: { tone?: "dark" | "light" }) {
  const { t } = useTranslation();
  const { state, updateUser } = useAuth();
  const active = currentLanguage();

  function choose(language: Language) {
    if (language === active) return;
    setLanguage(language);
    if (state.status === "authenticated") {
      // Best effort: the page is already switched; the account catches up.
      accountsApi
        .updateMe({ preferred_language: language })
        .then(updateUser)
        .catch(() => undefined);
    }
  }

  return (
    <div role="group" aria-label={t("Language")} className="flex items-center gap-0.5">
      {LANGUAGES.map((language) => (
        <button
          key={language}
          type="button"
          lang={language}
          aria-pressed={language === active}
          aria-label={NAMES[language]}
          onClick={() => choose(language)}
          className={cn(
            "rounded-md px-2 py-1 text-xs font-semibold uppercase transition-colors",
            tone === "dark"
              ? language === active
                ? "bg-white/15 text-white"
                : "text-slate-400 hover:text-white"
              : language === active
                ? "bg-sky-50 text-sky-800"
                : "text-slate-500 hover:text-slate-900",
          )}
        >
          {language}
        </button>
      ))}
    </div>
  );
}
