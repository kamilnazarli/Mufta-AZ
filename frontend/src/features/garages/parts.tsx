import { BadgeCheck, FlaskConical, Heart, Star } from "lucide-react";
import { Link, useLocation } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/accounts/AuthProvider";
import { cn } from "@/lib/utils";

import type { Rating } from "./api";
import { formatRating } from "./format";
import type { SavedGarages } from "./useSavedGarages";

export function RatingSummary({ rating, className }: { rating: Rating; className?: string }) {
  const { t } = useTranslation();
  if (rating.average === null) {
    return <span className={cn("text-sm text-slate-500", className)}>{t("No reviews yet")}</span>;
  }
  const reviews = t("{{count}} reviews", { count: rating.count });
  return (
    <span
      className={cn("inline-flex items-center gap-1 text-sm", className)}
      aria-label={t("Rated {{rating}} out of 5 from {{reviews}}", { rating: formatRating(rating.average), reviews })}
    >
      <Star className="size-4 fill-amber-400 text-amber-400" aria-hidden="true" />
      <span className="font-semibold text-slate-900">{formatRating(rating.average)}</span>
      <span className="text-slate-500">({reviews})</span>
    </span>
  );
}

export function OpenStatus({ isOpen }: { isOpen: boolean | null }) {
  const { t } = useTranslation();
  if (isOpen === null) return <span className="text-sm text-slate-500">{t("Hours not listed")}</span>;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 text-sm font-medium",
        isOpen ? "text-emerald-700" : "text-slate-600",
      )}
    >
      <span
        aria-hidden="true"
        className={cn("size-2 rounded-full", isOpen ? "bg-emerald-500" : "bg-slate-400")}
      />
      {isOpen ? t("Open now") : t("Closed now")}
    </span>
  );
}

/** Demo garages are fictional; the label must always be visible. */
export function DemoBadge({ className }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      title={t("A fictional garage used for testing. Not a real business.")}
      className={cn(
        "inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900",
        className,
      )}
    >
      <FlaskConical className="size-3" aria-hidden="true" />
      {t("Demo")}
      <span className="sr-only"> {t("(fictional garage, not a real business)")}</span>
    </span>
  );
}

export function VerifiedBadge({ className }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      title={t("Verified by Mufta.az")}
      className={cn(
        "inline-flex items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 text-xs font-semibold text-sky-800",
        className,
      )}
    >
      <BadgeCheck className="size-3.5" aria-hidden="true" />
      {t("Verified")}
    </span>
  );
}

/**
 * Heart toggle. Visitors who are not logged in are sent to log in and
 * brought back to the same page.
 */
export function SaveButton({
  garage,
  saved,
  className,
  withLabel = false,
}: {
  garage: { id: string; name: string };
  saved: SavedGarages;
  className?: string;
  withLabel?: boolean;
}) {
  const { t } = useTranslation();
  const { state } = useAuth();
  const location = useLocation();
  const isSaved = saved.isSaved(garage.id);

  if (state.status !== "authenticated") {
    return (
      <Button asChild variant="outline" size={withLabel ? "lg" : "icon-lg"} className={className}>
        <Link
          to="/login"
          state={{ from: `${location.pathname}${location.search}` }}
          aria-label={withLabel ? undefined : t("Log in to save {{name}}", { name: garage.name })}
        >
          <Heart aria-hidden="true" data-icon={withLabel ? "inline-start" : undefined} />
          {withLabel ? t("Log in to save") : null}
        </Link>
      </Button>
    );
  }

  const label = isSaved ? t("Remove {{name}} from saved", { name: garage.name }) : t("Save {{name}}", { name: garage.name });
  return (
    <Button
      type="button"
      variant="outline"
      size={withLabel ? "lg" : "icon-lg"}
      className={className}
      aria-pressed={isSaved ?? false}
      aria-label={withLabel ? undefined : label}
      disabled={isSaved === null || saved.isPending(garage.id)}
      onClick={() => void saved.toggle(garage)}
    >
      <Heart
        aria-hidden="true"
        data-icon={withLabel ? "inline-start" : undefined}
        className={cn(isSaved && "fill-rose-500 text-rose-500")}
      />
      {withLabel ? (isSaved ? t("Saved") : t("Save")) : null}
    </Button>
  );
}
