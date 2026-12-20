import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";

import { AccountLayout } from "./AccountLayout";
import { useAuth } from "./authContext";
import { describeError } from "./errorMessages";
import { ResendConfirmation } from "./ResendConfirmation";
import { ApiError } from "@/shared/api/client";
import { FormError, FormField } from "./FormField";

/** Where to go after logging in: the page that sent the visitor here, or the account page. */
function useReturnPath(): string {
  const location = useLocation();
  const from: unknown = (location.state as { from?: unknown } | null)?.from;
  // Only same-site paths, never a full URL.
  return typeof from === "string" && from.startsWith("/") && !from.startsWith("//")
    ? from
    : "/account";
}

export function LoginPage() {
  const { t } = useTranslation();
  const { state, login } = useAuth();
  const navigate = useNavigate();
  const returnPath = useReturnPath();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState(false);

  if (state.status === "authenticated" && !pending) return <Navigate to={returnPath} replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setUnconfirmed(false);
    setPending(true);
    try {
      await login({ email, password });
      void navigate(returnPath, { replace: true });
    } catch (err) {
      setError(describeError(err).text);
      setUnconfirmed(err instanceof ApiError && err.code === "email_not_verified");
      setPending(false);
    }
  }

  return (
    <AccountLayout
      title={t("Log in")}
      intro={
        <>
          {t("New to Mufta.az?")}{" "}
          <Link to="/register" className="font-medium text-sky-700 underline-offset-4 hover:underline">
            {t("Create an account")}
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} noValidate className="grid gap-4">
        <FormError message={error} />
        {unconfirmed && <ResendConfirmation email={email} />}
        <FormField
          label={t("Email")}
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <FormField
          label={t("Password")}
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Link
          to="/forgot-password"
          className="-mt-2 justify-self-end text-sm font-medium text-sky-700 underline-offset-4 hover:underline"
        >
          {t("Forgot password?")}
        </Link>
        <Button type="submit" size="lg" className="mt-2 h-10" disabled={pending || !email || !password}>
          {pending ? t("Logging in…") : t("Log in")}
        </Button>
      </form>
    </AccountLayout>
  );
}
