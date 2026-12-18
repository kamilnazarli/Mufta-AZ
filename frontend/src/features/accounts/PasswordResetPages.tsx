import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { i18n } from "@/i18n";

import { accountsApi, PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "./api";
import { AccountLayout } from "./AccountLayout";
import { describeError } from "./errorMessages";
import { FormError, FormField } from "./FormField";
import { useLinkToken } from "./useLinkToken";

const LINK = "font-medium text-sky-700 underline-offset-4 hover:underline";
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** Asks for an email address and sends a reset link to it, if an account uses it. */
export function ForgotPasswordPage() {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [sent, setSent] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError(t("Enter a valid email address."));
      return;
    }
    setPending(true);
    try {
      await accountsApi.requestPasswordReset(email.trim());
      setSent(true);
    } catch (err) {
      setError(describeError(err).text);
    } finally {
      setPending(false);
    }
  }

  if (sent) {
    return (
      <AccountLayout title={t("Check your email")}>
        <p role="status" className="text-slate-700">
          {t(
            "If an account uses {{email}}, we sent it a link to choose a new password. The link works for 1 hour.",
            { email: email.trim() },
          )}
        </p>
        <p className="mt-4 text-sm text-slate-600">
          {t("No email after a few minutes? Check your spam folder, or try again.")}
        </p>
        <Link to="/login" className={`mt-6 inline-block text-sm ${LINK}`}>
          {t("Back to log in")}
        </Link>
      </AccountLayout>
    );
  }

  return (
    <AccountLayout
      title={t("Forgot your password?")}
      intro={t("Enter your account's email and we will send you a link to choose a new password.")}
    >
      <form onSubmit={handleSubmit} noValidate className="grid gap-4">
        <FormError message={error} />
        <FormField
          label={t("Email")}
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Button type="submit" size="lg" className="mt-2 h-10" disabled={pending || !email}>
          {pending ? t("Sending…") : t("Send reset link")}
        </Button>
        <Link to="/login" className={`text-center text-sm ${LINK}`}>
          {t("Back to log in")}
        </Link>
      </form>
    </AccountLayout>
  );
}

function passwordProblem(password: string): string | null {
  if (password.length < PASSWORD_MIN_LENGTH)
    return i18n.t("Use at least {{count}} characters.", { count: PASSWORD_MIN_LENGTH });
  if (password.length > PASSWORD_MAX_LENGTH)
    return i18n.t("Use at most {{count}} characters.", { count: PASSWORD_MAX_LENGTH });
  return null;
}

/** Opened from the emailed link: sets a new password with the link's token. */
export function ResetPasswordPage() {
  const { t } = useTranslation();
  const token = useLinkToken();
  const [password, setPassword] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState(false);

  if (!token) {
    return <InvalidLink />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const problem = passwordProblem(password);
    setFieldError(problem);
    if (problem || !token) return;
    setPending(true);
    try {
      await accountsApi.confirmPasswordReset(token, password);
      setDone(true);
    } catch (err) {
      const described = describeError(err);
      if (described.field === "password") setFieldError(described.text);
      else setError(described.text);
    } finally {
      setPending(false);
    }
  }

  if (done) {
    return (
      <AccountLayout title={t("Password changed")}>
        <p role="status" className="text-slate-700">
          {t("Your new password is set, and you were logged out on every device. Log in with the new password.")}
        </p>
        <Link to="/login" className={`mt-6 inline-block ${LINK}`}>
          {t("Log in")}
        </Link>
      </AccountLayout>
    );
  }

  return (
    <AccountLayout title={t("Choose a new password")}>
      <form onSubmit={handleSubmit} noValidate className="grid gap-4">
        <FormError message={error} />
        <FormField
          label={t("New password")}
          type="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={fieldError}
          hint={t("At least {{count}} characters. A short phrase is easiest to remember.", {
            count: PASSWORD_MIN_LENGTH,
          })}
        />
        <Button type="submit" size="lg" className="mt-2 h-10" disabled={pending || !password}>
          {pending ? t("Saving…") : t("Set new password")}
        </Button>
        {error ? (
          <Link to="/forgot-password" className={`text-center text-sm ${LINK}`}>
            {t("Request a new link")}
          </Link>
        ) : null}
      </form>
    </AccountLayout>
  );
}

function InvalidLink() {
  const { t } = useTranslation();
  return (
    <AccountLayout title={t("Link not valid")}>
      <p className="text-slate-700">{t("This link is invalid or has expired. Please request a new one.")}</p>
      <Link to="/forgot-password" className={`mt-6 inline-block ${LINK}`}>
        {t("Request a new link")}
      </Link>
    </AccountLayout>
  );
}
