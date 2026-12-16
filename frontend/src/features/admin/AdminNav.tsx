import { NavLink } from "react-router";

import { cn } from "@/lib/utils";

/** The admin pages. Each page checks the role too, and the API enforces it. */
export const ADMIN_PAGES = [
  { to: "/admin/garages", label: "Garages" },
  { to: "/admin/categories", label: "Categories" },
  { to: "/admin/users", label: "Users" },
  { to: "/admin/disputes", label: "Disputes" },
  { to: "/admin/reviews", label: "Reviews" },
  { to: "/admin/reports", label: "Community reports" },
  { to: "/admin/audit-log", label: "Audit log" },
] as const;

export function AdminNav() {
  return (
    <nav aria-label="Admin" className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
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
          {page.label}
        </NavLink>
      ))}
    </nav>
  );
}
