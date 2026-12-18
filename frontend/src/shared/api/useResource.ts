import { useCallback, useEffect, useState } from "react";

export type Resource<T> =
  | { status: "loading"; data: null; error: null; reload: () => void; set: (data: T) => void }
  | { status: "error"; data: null; error: unknown; reload: () => void; set: (data: T) => void }
  | { status: "ready"; data: T; error: null; reload: () => void; set: (data: T) => void };

/**
 * Loads one thing from the API. `key` names it: when the key changes, it loads
 * again. `set` swaps in a newer copy the server returned after a command,
 * so the page always shows the server's state rather than a guess.
 */
export function useResource<T>(key: string, load: (signal: AbortSignal) => Promise<T>): Resource<T> {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ key: string; data?: T; error?: unknown } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then((data) => setState({ key, data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState({ key, error });
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `load` is a new function each render; `key` names what it loads.
  }, [key, attempt]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  const set = useCallback((data: T) => setState({ key, data }), [key]);

  if (!state || state.key !== key) return { status: "loading", data: null, error: null, reload, set };
  if ("data" in state && state.data !== undefined) {
    return { status: "ready", data: state.data, error: null, reload, set };
  }
  return { status: "error", data: null, error: state.error, reload, set };
}
