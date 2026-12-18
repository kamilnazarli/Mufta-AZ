import { Suspense, lazy, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import {
  CircleAlert,
  Crosshair,
  List,
  LoaderCircle,
  LocateFixed,
  Map as MapIcon,
  MapPinned,
  Search,
  SearchX,
  X,
} from "lucide-react";

import { N_ } from "@/i18n";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { describeError } from "@/features/accounts/errorMessages";
import { cn } from "@/lib/utils";
import { useUserLocation } from "@/shared/map/locationContext";
import type { LatLon } from "@/shared/map/azerbaijan";
import { useToast } from "@/shared/ui/toastContext";

import { garageQueryString, garagesApi } from "./api";
import type { City, GarageCard as Garage, GarageQuery, ServiceCategory, SortOrder } from "./api";
import { GarageCard, GarageCardSkeleton } from "./GarageCard";
import { localName } from "./format";
import { MIN_RATING_OPTIONS, useGarageFilters } from "./useGarageFilters";
import type { GarageFilters } from "./useGarageFilters";
import { useSavedGarages } from "./useSavedGarages";

// Leaflet is only downloaded when someone opens the map.
const GarageMap = lazy(() => import("./GarageMap"));

const PAGE_SIZE = 12;
const MAP_LIMIT = 100;
const SEARCH_DELAY_MS = 350;

const SORT_LABELS: Record<SortOrder, string> = {
  rating: N_("Highest rated"),
  price: N_("Lowest price"),
  distance: N_("Nearest"),
};

export function GaragesPage() {
  const { t } = useTranslation();
  const { filters, update, clear, isFiltered } = useGarageFilters();
  const location = useUserLocation();
  const saved = useSavedGarages();
  const [picking, setPicking] = useState(false);
  const [wantNearest, setWantNearest] = useState(false);

  // Nearest needs a location; until there is one, results stay by rating.
  const sort: SortOrder = filters.sort === "distance" && !location.origin ? "rating" : filters.sort;
  const results = useGarageResults(filters, sort, location.origin);

  // After "Use my location" succeeds, sort by distance: that is why it was pressed.
  useEffect(() => {
    if (wantNearest && location.status === "set") {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- Acts on the result of the location request the user started.
      setWantNearest(false);
      update({ sort: "distance" }, { replace: true });
    } else if (wantNearest && location.status !== "locating") {
      setWantNearest(false);
    }
  }, [wantNearest, location.status, update]);

  function useDeviceLocation() {
    setPicking(false);
    setWantNearest(true);
    location.locate();
  }

  function startPicking() {
    setPicking(true);
    update({ view: "map" });
  }

  function handlePick(point: LatLon) {
    if (location.pick(point)) {
      setPicking(false);
      update({ sort: "distance" }, { replace: true });
    }
  }

  return (
    <div className="flex-1 bg-slate-50">
      <section className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-5 pt-10 pb-6">
          <h1 className="text-3xl font-bold tracking-tight md:text-4xl">{t("Garages")}</h1>
          <p className="mt-2 text-slate-600">
            {t("Find independent garages in Azerbaijan and compare ratings, services and prices.")}
          </p>
          <div className="mt-6 grid gap-3 lg:grid-cols-[1fr_auto]">
            <SearchBox value={filters.q} onSearch={(q) => update({ q }, { replace: true })} />
            <LocationControl
              onLocate={useDeviceLocation}
              onPick={startPicking}
              picking={picking}
            />
          </div>
          <CategoryChips selected={filters.category} onSelect={(category) => update({ category })} />
        </div>
      </section>

      <div className="mx-auto max-w-6xl px-5 py-6">
        <Toolbar filters={filters} total={results.total} loading={results.status === "loading"} update={update} />

        {filters.sort === "distance" && !location.origin ? (
          <Notice>
            {t("To sort by nearest, use your location or pick it on the map. Showing the highest rated for now.")}
          </Notice>
        ) : null}

        {filters.view === "map" ? (
          <div className="mt-4">
            {picking ? (
              <Notice tone="info">
                <span className="flex flex-wrap items-center gap-3">
                  <Crosshair className="size-4" aria-hidden="true" />
                  {t("Click the map where you are (in Azerbaijan).")}
                  <Button size="sm" variant="outline" onClick={() => setPicking(false)}>
                    {t("Cancel")}
                  </Button>
                </span>
              </Notice>
            ) : null}
            <Suspense
              fallback={
                <div className="grid h-[480px] place-items-center rounded-2xl border border-slate-200 bg-white text-slate-500">
                  {t("Loading map…")}
                </div>
              }
            >
              <GarageMap
                label={t("Map of garages")}
                garages={results.items}
                origin={location.origin}
                onPick={picking ? handlePick : undefined}
                className="h-[480px] overflow-hidden rounded-2xl border border-slate-200"
              />
            </Suspense>
            {results.total > MAP_LIMIT ? (
              <p className="mt-2 text-sm text-slate-500">
                {t("The map shows the first {{count}} matches. Add filters to narrow them down.", { count: MAP_LIMIT })}
              </p>
            ) : null}
          </div>
        ) : null}

        <Results results={results} saved={saved} isFiltered={isFiltered} onClear={clear} />

        {filters.view === "list" && results.status === "ready" && results.items.length < results.total ? (
          <div className="mt-8 flex justify-center">
            <Button
              size="lg"
              variant="outline"
              className="h-11 px-6"
              onClick={results.loadMore}
              disabled={results.loadingMore}
            >
              {results.loadingMore ? t("Loading…") : t("Show more garages ({{count}} left)", { count: results.total - results.items.length })}
            </Button>
          </div>
        ) : null}
      </div>
    </div>
  );
}

// --- Data -----------------------------------------------------------------------

type Results = {
  status: "loading" | "ready" | "error";
  items: Garage[];
  total: number;
  error: unknown;
  loadingMore: boolean;
  loadMore: () => void;
  retry: () => void;
};

function useGarageResults(filters: GarageFilters, sort: SortOrder, origin: LatLon | null): Results {
  const { t } = useTranslation();
  const toast = useToast();
  const query: GarageQuery = {
    q: filters.q || undefined,
    city: filters.city || undefined,
    category: filters.category || undefined,
    minRating: filters.minRating ?? undefined,
    sort,
    origin: sort === "distance" || origin ? origin : null,
    limit: filters.view === "map" ? MAP_LIMIT : PAGE_SIZE,
    offset: 0,
  };
  const key = garageQueryString(query);
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ key: string; items: Garage[]; total: number } | null>(null);
  const [error, setError] = useState<{ key: string; error: unknown } | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Clears an earlier error, so a retry of the same key shows loading again.
    setError(null);
    garagesApi
      .list(query, { signal: controller.signal })
      .then((page) => setState({ key, items: page.items, total: page.total }))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError({ key, error: err });
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- Keyed on `key`, which fully describes the query (the object is new each render).
  }, [key, attempt]);

  const current = state && state.key === key ? state : null;
  const failed = error && error.key === key ? error.error : null;

  async function loadMore() {
    if (!current) return;
    setLoadingMore(true);
    try {
      const page = await garagesApi.list({ ...query, offset: current.items.length });
      setState((previous) =>
        previous && previous.key === key
          ? { key, items: [...previous.items, ...page.items], total: page.total }
          : previous,
      );
    } catch (err) {
      toast({ title: t("Could not load more garages"), description: describeError(err).text, tone: "error" });
    } finally {
      setLoadingMore(false);
    }
  }

  return {
    status: failed ? "error" : current ? "ready" : "loading",
    items: current?.items ?? [],
    total: current?.total ?? 0,
    error: failed,
    loadingMore,
    loadMore: () => void loadMore(),
    retry: () => setAttempt((n) => n + 1),
  };
}

function useCatalogue<T>(load: (signal: AbortSignal) => Promise<T>): T | null {
  const [value, setValue] = useState<T | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then(setValue)
      .catch(() => {
        // Filters stay usable without their option lists.
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- Loaded once per page visit.
  }, []);
  return value;
}

// --- Pieces ------------------------------------------------------------------------

function SearchBox({ value, onSearch }: { value: string; onSearch: (q: string) => void }) {
  const { t } = useTranslation();
  const [text, setText] = useState(value);

  // Follow the URL when it changes from outside (back button, "Clear filters").
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Follows the URL when it changes from outside.
    setText((current) => (current.trim() === value ? current : value));
  }, [value]);

  // Search as you type, after a short pause.
  useEffect(() => {
    const q = text.trim();
    if (q === value) return;
    const timer = window.setTimeout(() => onSearch(q), SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [text, value, onSearch]);

  return (
    <form
      role="search"
      aria-label={t("Search garages")}
      onSubmit={(event) => {
        event.preventDefault();
        onSearch(text.trim());
      }}
      className="relative"
    >
      <label htmlFor="garage-search" className="sr-only">
        {t("Search garages by name")}
      </label>
      <Search
        className="pointer-events-none absolute top-1/2 left-3 size-4.5 -translate-y-1/2 text-slate-400"
        aria-hidden="true"
      />
      <Input
        id="garage-search"
        type="search"
        value={text}
        maxLength={100}
        onChange={(event) => setText(event.target.value)}
        placeholder={t("Search garages by name")}
        className="h-11 pl-10 text-base"
      />
    </form>
  );
}

const LOCATION_PROBLEMS: Partial<Record<string, string>> = {
  denied: N_("Location access was blocked. You can pick your location on the map instead."),
  unavailable: N_("Your location could not be found. You can pick it on the map instead."),
  outside_azerbaijan:
    N_("That location is outside Azerbaijan. Mufta.az works in Azerbaijan: pick a location on the map."),
};

function LocationControl({
  onLocate,
  onPick,
  picking,
}: {
  onLocate: () => void;
  onPick: () => void;
  picking: boolean;
}) {
  const { t } = useTranslation();
  const { status, source, clear } = useUserLocation();
  const problem = LOCATION_PROBLEMS[status];

  return (
    <div className="grid gap-2">
      {status === "set" ? (
        <div className="flex h-11 items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 text-sm text-emerald-900">
          <LocateFixed className="size-4 shrink-0" aria-hidden="true" />
          <span>{source === "map" ? t("Using the location you picked") : t("Using your location")}</span>
          <Button variant="ghost" size="sm" onClick={onPick} className="text-emerald-900">
            {t("Change")}
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={clear} aria-label={t("Stop using my location")}>
            <X aria-hidden="true" />
          </Button>
        </div>
      ) : (
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="lg"
            className="h-11 flex-1 px-4"
            onClick={onLocate}
            disabled={status === "locating"}
          >
            {status === "locating" ? (
              <LoaderCircle data-icon="inline-start" className="animate-spin" aria-hidden="true" />
            ) : (
              <LocateFixed data-icon="inline-start" aria-hidden="true" />
            )}
            {status === "locating" ? t("Finding you…") : t("Use my location")}
          </Button>
          <Button
            variant="outline"
            size="lg"
            className="h-11 px-4"
            onClick={onPick}
            aria-pressed={picking}
          >
            <MapPinned data-icon="inline-start" aria-hidden="true" />
            {t("Pick on map")}
          </Button>
        </div>
      )}
      {problem ? (
        <p role="alert" className="max-w-md text-sm text-amber-800">
          {t(problem)}
        </p>
      ) : null}
    </div>
  );
}

function CategoryChips({ selected, onSelect }: { selected: string; onSelect: (code: string) => void }) {
  const { t } = useTranslation();
  const categories = useCatalogue<ServiceCategory[]>((signal) => garagesApi.categories({ signal }));
  if (!categories) return <div className="mt-5 h-8" aria-hidden="true" />;

  const chip = (code: string, label: string) => {
    const active = selected === code;
    return (
      <li key={code || "all"}>
        <button
          type="button"
          aria-pressed={active}
          onClick={() => onSelect(code)}
          className={cn(
            "rounded-full border px-3.5 py-1.5 text-sm font-medium whitespace-nowrap transition-colors",
            active
              ? "border-sky-700 bg-sky-700 text-white"
              : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50",
          )}
        >
          {label}
        </button>
      </li>
    );
  };

  return (
    <ul aria-label={t("Service category")} className="-mx-5 mt-5 flex gap-2 overflow-x-auto px-5 pb-1">
      {chip("", t("All services"))}
      {categories.map((category) => chip(category.code, localName(category)))}
    </ul>
  );
}

function Toolbar({
  filters,
  total,
  loading,
  update,
}: {
  filters: GarageFilters;
  total: number;
  loading: boolean;
  update: (changes: Partial<GarageFilters>) => void;
}) {
  const { t } = useTranslation();
  const cities = useCatalogue<City[]>((signal) => garagesApi.cities({ signal }));

  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <p aria-live="polite" className="text-sm font-medium text-slate-700">
        {loading ? t("Searching…") : t("{{count}} garages found", { count: total })}
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <Select
          label={t("City")}
          value={filters.city}
          onChange={(city) => update({ city })}
          options={[
            { value: "", label: t("All cities") },
            ...(cities ?? []).map((c) => ({ value: c.city, label: `${c.city} (${c.garage_count})` })),
            // Keep a city from a shared link visible even before the list loads.
            ...(filters.city && !cities?.some((c) => c.city === filters.city)
              ? [{ value: filters.city, label: filters.city }]
              : []),
          ]}
        />
        <Select
          label={t("Rating")}
          value={filters.minRating === null ? "" : String(filters.minRating)}
          onChange={(value) => update({ minRating: value ? Number(value) : null })}
          options={[
            { value: "", label: t("Any rating") },
            ...MIN_RATING_OPTIONS.map((r) => ({ value: String(r), label: t("{{rating}}★ and up", { rating: r }) })),
          ]}
        />
        <Select
          label={t("Sort by")}
          value={filters.sort}
          onChange={(sort) => update({ sort: sort as SortOrder })}
          options={(Object.keys(SORT_LABELS) as SortOrder[]).map((s) => ({ value: s, label: t(SORT_LABELS[s]) }))}
        />
        <div role="group" aria-label={t("View")} className="flex rounded-lg border border-slate-200 bg-white p-0.5">
          <ViewButton active={filters.view === "list"} onClick={() => update({ view: "list" })} icon={<List aria-hidden="true" />}>
            {t("List")}
          </ViewButton>
          <ViewButton active={filters.view === "map"} onClick={() => update({ view: "map" })} icon={<MapIcon aria-hidden="true" />}>
            {t("Map")}
          </ViewButton>
        </div>
      </div>
    </div>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  const id = `filter-${label.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="text-xs font-medium text-slate-500">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-sm text-slate-900 shadow-xs outline-none focus-visible:border-sky-600 focus-visible:ring-3 focus-visible:ring-sky-600/20"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}

function ViewButton({
  active,
  onClick,
  icon,
  children,
}: {
  active: boolean;
  onClick: () => void;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "flex h-8 items-center gap-1.5 rounded-md px-3 text-sm font-medium [&_svg]:size-4",
        active ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100",
      )}
    >
      {icon}
      {children}
    </button>
  );
}

function Notice({ children, tone = "warning" }: { children: ReactNode; tone?: "warning" | "info" }) {
  return (
    <div
      className={cn(
        "mt-4 rounded-xl border px-4 py-3 text-sm",
        tone === "warning" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-sky-200 bg-sky-50 text-sky-900",
      )}
    >
      {children}
    </div>
  );
}

function Results({
  results,
  saved,
  isFiltered,
  onClear,
}: {
  results: Results;
  saved: ReturnType<typeof useSavedGarages>;
  isFiltered: boolean;
  onClear: () => void;
}) {
  const { t } = useTranslation();
  if (results.status === "error") {
    return (
      <div role="alert" className="mt-6 flex flex-col items-center gap-3 rounded-2xl border border-red-200 bg-white px-6 py-12 text-center">
        <CircleAlert className="size-8 text-red-500" aria-hidden="true" />
        <p className="font-semibold">{t("Garages could not be loaded")}</p>
        <p className="max-w-md text-sm text-slate-600">{describeError(results.error).text}</p>
        <Button variant="outline" size="lg" onClick={results.retry}>
          {t("Try again")}
        </Button>
      </div>
    );
  }

  if (results.status === "loading") {
    return (
      <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }, (_, i) => (
          <GarageCardSkeleton key={i} />
        ))}
      </div>
    );
  }

  if (results.items.length === 0) {
    return (
      <div className="mt-6 flex flex-col items-center gap-3 rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-14 text-center">
        <SearchX className="size-8 text-slate-400" aria-hidden="true" />
        <p className="font-semibold">{isFiltered ? t("No garages match your filters") : t("No garages listed yet")}</p>
        <p className="max-w-md text-sm text-slate-600">
          {isFiltered
            ? t("Try another name, city or service, or lower the minimum rating.")
            : t("Garages appear here once they join Mufta.az.")}
        </p>
        {isFiltered ? (
          <Button variant="outline" size="lg" onClick={onClear}>
            {t("Clear filters")}
          </Button>
        ) : null}
      </div>
    );
  }

  return (
    <ul aria-label={t("Garages")} className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {results.items.map((garage) => (
        <li key={garage.id} className="flex">
          <div className="flex w-full">
            <GarageCard garage={garage} saved={saved} />
          </div>
        </li>
      ))}
    </ul>
  );
}
