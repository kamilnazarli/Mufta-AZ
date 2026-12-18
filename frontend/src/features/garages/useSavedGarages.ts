import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/features/accounts/authContext";
import { describeError } from "@/features/accounts/errorMessages";
import { useToast } from "@/shared/ui/toastContext";

import { garagesApi } from "./api";

export type SavedGarages = {
  /** Null while unknown (logged out, or still loading). */
  isSaved: (garageId: string) => boolean | null;
  isPending: (garageId: string) => boolean;
  toggle: (garage: { id: string; name: string }) => Promise<void>;
};

/**
 * The logged-in user's saved garages. Toggling updates the heart at once and
 * rolls back with an error message if the server refuses.
 */
export function useSavedGarages(): SavedGarages {
  const { state } = useAuth();
  const toast = useToast();
  const { t } = useTranslation();
  const userId = state.status === "authenticated" ? state.user.id : null;
  const [saved, setSaved] = useState<{ userId: string; ids: Set<string> } | null>(null);
  const [pending, setPending] = useState<ReadonlySet<string>>(new Set());

  useEffect(() => {
    if (!userId) return;
    const controller = new AbortController();
    garagesApi
      .savedIds({ signal: controller.signal })
      .then((ids) => setSaved({ userId, ids }))
      .catch(() => {
        // Without the list the hearts stay neutral; saving still works.
        if (!controller.signal.aborted) setSaved({ userId, ids: new Set() });
      });
    return () => controller.abort();
  }, [userId]);

  // Ignore a list that belongs to a previous user.
  const ids = saved && saved.userId === userId ? saved.ids : null;

  const setOne = useCallback((garageId: string, value: boolean) => {
    setSaved((current) => {
      if (!current) return current;
      const next = new Set(current.ids);
      if (value) next.add(garageId);
      else next.delete(garageId);
      return { ...current, ids: next };
    });
  }, []);

  const toggle = useCallback(
    async (garage: { id: string; name: string }) => {
      if (!ids) return;
      const save = !ids.has(garage.id);
      setOne(garage.id, save);
      setPending((current) => new Set(current).add(garage.id));
      try {
        if (save) await garagesApi.save(garage.id);
        else await garagesApi.unsave(garage.id);
        toast({ title: save ? t("Saved {{name}}", { name: garage.name }) : t("Removed {{name}} from saved", { name: garage.name }) });
      } catch (error) {
        setOne(garage.id, !save);
        toast({
          title: save ? t("Could not save the garage") : t("Could not remove the garage"),
          description: describeError(error).text,
          tone: "error",
        });
      } finally {
        setPending((current) => {
          const next = new Set(current);
          next.delete(garage.id);
          return next;
        });
      }
    },
    [ids, setOne, toast, t],
  );

  return {
    isSaved: (garageId) => (ids ? ids.has(garageId) : null),
    isPending: (garageId) => pending.has(garageId),
    toggle,
  };
}
