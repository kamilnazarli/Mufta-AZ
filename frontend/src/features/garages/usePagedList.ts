import { useCallback, useEffect, useState } from "react";

import type { Page } from "./api";

export type PagedList<T> = {
  status: "loading" | "error" | "ready";
  items: T[];
  total: number;
  error: unknown;
  loadingMore: boolean;
  /** Resolves false when the next page could not be loaded. */
  loadMore: () => Promise<boolean>;
  retry: () => void;
  /** Show an item the user just created at the top. */
  prepend: (item: T) => void;
  /** Swap in an updated item (matched by id). */
  replace: (item: T) => void;
};

type Loaded<T> = { key: string; items: T[]; total: number };

/**
 * A list read page by page ("Show more"). `key` identifies the list: when it
 * changes, the list starts again from the first page.
 */
export function usePagedList<T extends { id: string }>(
  key: string,
  load: (offset: number, signal?: AbortSignal) => Promise<Page<T>>,
): PagedList<T> {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<Loaded<T> | null>(null);
  const [error, setError] = useState<{ key: string; error: unknown } | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Clears an earlier error, so a retry of the same key shows loading again.
    setError(null);
    load(0, controller.signal)
      .then((page) => setState({ key, items: page.items, total: page.total }))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError({ key, error: err });
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `load` is a new function each render; `key` names the list it reads.
  }, [key, attempt]);

  const current = state && state.key === key ? state : null;
  const failed = error && error.key === key ? error.error : null;

  const update = useCallback(
    (change: (list: Loaded<T>) => Loaded<T>) =>
      setState((previous) => (previous && previous.key === key ? change(previous) : previous)),
    [key],
  );

  async function loadMore(): Promise<boolean> {
    if (!current) return false;
    setLoadingMore(true);
    try {
      const page = await load(current.items.length);
      update((list) => {
        const known = new Set(list.items.map((item) => item.id));
        // Skip items already shown (e.g. one the user added since the first page).
        const fresh = page.items.filter((item) => !known.has(item.id));
        return { ...list, items: [...list.items, ...fresh], total: page.total };
      });
      return true;
    } catch {
      return false;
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
    loadMore,
    retry: () => setAttempt((n) => n + 1),
    prepend: (item) => update((list) => ({ ...list, items: [item, ...list.items], total: list.total + 1 })),
    replace: (item) =>
      update((list) => ({ ...list, items: list.items.map((old) => (old.id === item.id ? item : old)) })),
  };
}
