import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { formatLongDate } from "@/features/garages/format";
import { N_ } from "@/i18n";

import type { Role, User } from "./api";
import { AccountLayout } from "./AccountLayout";
import { useAuth } from "./AuthProvider";
import { describeError } from "./errorMessages";
import { FormError } from "./FormField";

const ROLE_LABEL: Record<Role, string> = {
  CUSTOMER: N_("Car owner"),
  GARAGE_STAFF: N_("Garage staff"),
  ADMIN: N_("Administrator"),
};

/** The logged-in user's account. Rendered inside <RequireAuth>. */
export function AccountPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleLogout() {
    setError(null);
    setPending(true);
    try {
      await logout(() => void navigate("/", { replace: true }));
    } catch (err) {
      setError(describeError(err).text);
      setPending(false);
    }
  }

  return (
    <AccountLayout title={t("Hello, {{name}}", { name: user.full_name })} intro={t("Your Mufta.az account.")}>
      <dl className="grid gap-3 text-sm">
        <Row term={t("Email")} value={user.email} />
        <Row term={t("Account type")} value={t(ROLE_LABEL[user.role])} />
        <Row term={t("Phone")} value={user.phone ?? t("Not added")} />
        <Row term={t("Member since")} value={formatLongDate(user.created_at)} />
      </dl>
      <div className="mt-6 grid gap-3">
        <FormError message={error} />
        <Button variant="outline" size="lg" className="h-10" onClick={handleLogout} disabled={pending}>
          {pending ? t("Logging out…") : t("Log out")}
        </Button>
        <Link to="/" className="text-center text-sm text-sky-700 underline-offset-4 hover:underline">
          {t("Back to home")}
        </Link>
      </div>
    </AccountLayout>
  );
}

function Row({ term, value }: { term: string; value: string }) {
  return (
    <div className="flex justify-between gap-4 border-b border-slate-100 pb-3">
      <dt className="text-slate-500">{term}</dt>
      <dd className="text-right font-medium break-all">{value}</dd>
    </div>
  );
}
