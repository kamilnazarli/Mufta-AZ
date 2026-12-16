import { Wrench } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { AuthorRole } from "./api";

export function carLabel(post: { car_make: string | null; car_model: string | null; car_year: number | null }): string {
  return [post.car_make, post.car_model, post.car_year].filter(Boolean).join(" ");
}

/** "Aysel M. · Garage · 12 Dec 2026". Garage staff are labelled so readers know who answers. */
export function AuthorLine({ name, role, date }: { name: string; role: AuthorRole; date: string }) {
  const { t } = useTranslation();
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span className="font-medium text-slate-700">{name}</span>
      {role === "GARAGE_STAFF" ? (
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">
          <Wrench aria-hidden="true" className="size-3" /> {t("Garage")}
        </span>
      ) : null}
      <span>· {date}</span>
    </span>
  );
}
