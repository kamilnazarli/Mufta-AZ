import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { useTranslation } from "react-i18next";

import type { User } from "./api";
import { useAuth } from "./AuthProvider";

/**
 * Shows `children(user)` to logged-in visitors and sends others to /login,
 * returning them here afterwards. This is a convenience only: the API
 * refuses protected requests on its own.
 */
export function RequireAuth({ children }: { children: (user: User) => ReactNode }) {
  const { t } = useTranslation();
  const { state } = useAuth();
  const location = useLocation();

  switch (state.status) {
    case "loading":
      return (
        <p role="status" className="p-8 text-center text-slate-500">
          {t("Loading…")}
        </p>
      );
    case "anonymous":
      return <Navigate to="/login" replace state={{ from: location.pathname }} />;
    case "authenticated":
      return children(state.user);
    default: {
      const unreachable: never = state;
      return unreachable;
    }
  }
}
