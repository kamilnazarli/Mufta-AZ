import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { currentLanguage, i18n } from "@/i18n";

import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "./api";
import { AccountLayout } from "./AccountLayout";
import { useAuth } from "./AuthProvider";
import { describeError } from "./errorMessages";
import type { ErrorField } from "./errorMessages";
import { FormError, FormField } from "./FormField";

type Errors = Partial<Record<ErrorField, string>>;

/** Quick checks for instant feedback; the server re-checks everything. */
function checkLocally(fullName: string, email: string, password: string): Errors {
  const errors: Errors = {};
  if (!fullName.trim()) errors.full_name = i18n.t("Enter your name.");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) errors.email = i18n.t("Enter a valid email address.");
  if (password.length < PASSWORD_MIN_LENGTH) errors.password = i18n.t("Use at least {{count}} characters.", { count: PASSWORD_MIN_LENGTH });
  else if (password.length > PASSWORD_MAX_LENGTH) errors.password = i18n.t("Use at most {{count}} characters.", { count: PASSWORD_MAX_LENGTH });
  return errors;
}

export function RegisterPage() {
  const { t } = useTranslation();
  const { state, register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [pending, setPending] = useState(false);

  if (state.status === "authenticated" && !pending) return <Navigate to="/account" replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const local = checkLocally(fullName, email, password);
    setErrors(local);
    if (Object.keys(local).length > 0) return;

    setPending(true);
    try {
      // Registration logs the new customer in straight away (owner decision).
      await register({ full_name: fullName.trim(), email: email.trim(), password, preferred_language: currentLanguage() });
      void navigate("/account", { replace: true });
    } catch (err) {
      const { field, text } = describeError(err);
      setErrors({ [field]: text });
      setPending(false);
    }
  }

  return (
    <AccountLayout
      title={t("Create your account")}
      intro={
        <>
          {t("Already have an account?")}{" "}
          <Link to="/login" className="font-medium text-sky-700 underline-offset-4 hover:underline">
            {t("Log in")}
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} noValidate className="grid gap-4">
        <FormError message={errors.form ?? null} />
        <FormField
          label={t("Full name")}
          autoComplete="name"
          required
          maxLength={120}
          value={fullName}
          error={errors.full_name}
          onChange={(e) => setFullName(e.target.value)}
        />
        <FormField
          label={t("Email")}
          type="email"
          autoComplete="email"
          required
          maxLength={254}
          value={email}
          error={errors.email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <FormField
          label={t("Password")}
          type="password"
          autoComplete="new-password"
          required
          hint={t("At least {{count}} characters. A short phrase is easiest to remember.", { count: PASSWORD_MIN_LENGTH })}
          value={password}
          error={errors.password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" size="lg" className="mt-2 h-10" disabled={pending}>
          {pending ? t("Creating account…") : t("Create account")}
        </Button>
        <p className="text-xs text-slate-500">
          {t("Accounts here are for car owners. Garage accounts are set up with the Mufta.az team.")}
        </p>
      </form>
    </AccountLayout>
  );
}
