import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";

import type { SortOrder } from "./api";

export type GarageView = "list" | "map";

export type GarageFilters = {
  q: string;
  city: string;
  category: string;
  minRating: number | null;
  sort: SortOrder;
  view: GarageView;
};

export const MIN_RATING_OPTIONS = [3, 4, 4.5] as const;
const SORTS: readonly SortOrder[] = ["rating", "price", "distance"];

/** Read filters from the URL; anything invalid falls back to the default. */
export function parseFilters(params: URLSearchParams): GarageFilters {
  const minRating = Number(params.get("min_rating"));
  const sort = params.get("sort") as SortOrder | null;
  return {
    q: (params.get("q") ?? "").slice(0, 100),
    city: params.get("city") ?? "",
    category: params.get("category") ?? "",
    minRating: (MIN_RATING_OPTIONS as readonly number[]).includes(minRating) ? minRating : null,
    sort: sort && SORTS.includes(sort) ? sort : "rating",
    view: params.get("view") === "map" ? "map" : "list",
  };
}

const PARAM: Record<keyof GarageFilters, string> = {
  q: "q",
  city: "city",
  category: "category",
  minRating: "min_rating",
  sort: "sort",
  view: "view",
};
const DEFAULTS: Partial<Record<keyof GarageFilters, string>> = { sort: "rating", view: "list" };

/**
 * Filters live in the URL, so results can be shared and the back button works.
 * The visitor's location is deliberately not part of it (see LocationProvider).
 */
export function useGarageFilters() {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => parseFilters(params), [params]);

  const update = useCallback(
    (changes: Partial<GarageFilters>, options: { replace?: boolean } = {}) => {
      setParams(
        (current) => {
          const next = new URLSearchParams(current);
          for (const [key, value] of Object.entries(changes) as [keyof GarageFilters, unknown][]) {
            const text = value === null || value === undefined ? "" : String(value);
            if (text === "" || text === DEFAULTS[key]) next.delete(PARAM[key]);
            else next.set(PARAM[key], text);
          }
          return next;
        },
        { replace: options.replace ?? false },
      );
    },
    [setParams],
  );

  const clear = useCallback(() => {
    setParams((current) => {
      const next = new URLSearchParams();
      const view = current.get("view");
      if (view) next.set("view", view);
      return next;
    });
  }, [setParams]);

  const isFiltered = Boolean(filters.q || filters.city || filters.category || filters.minRating);

  return { filters, update, clear, isFiltered };
}
