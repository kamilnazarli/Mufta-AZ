import { NavLink } from "react-router";
import { useTranslation } from "react-i18next";

import { N_ } from "@/i18n";
import { cn } from "@/lib/utils";

/** The admin pages. Each page checks the role too, and the API enforces it. */
const ADMIN_PAGES = [
  { to: "/admin/garages", label: N_("Garages") },
  { to: "/admin/categories", label: N_("Categories") },
  { to: "/admin/users", label: N_("Users") },
  { to: "/admin/disputes", label: N_("Disputes") },
  { to: "/admin/reviews", label: N_("Reviews") },
  { to: "/admin/reports", label: N_("Community reports") },
  { to: "/admin/help-articles", label: N_("Help articles") },
  { to: "/admin/audit-log", label: N_("Audit log") },
] as const;

export function AdminNav() {
  const { t } = useTranslation();
  return (
    <nav aria-label={t("Admin")} className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
      {ADMIN_PAGES.map((page) => (
        <NavLink
          key={page.to}
          to={page.to}
          className={({ isActive }) =>
            cn(
              "rounded-full px-3 py-1.5 text-sm font-medium",
              isActive ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-200",
            )
          }
        >
          {t(page.label)}
        </NavLink>
      ))}
    </nav>
  );
}
