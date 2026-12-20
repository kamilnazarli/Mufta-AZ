import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { accountsApi } from "./api";
import { AccountLayout } from "./AccountLayout";
import { useAuth } from "./authContext";
import { describeError } from "./errorMessages";
import { useLinkToken } from "./useLinkToken";

const LINK = "font-medium text-sky-700 underline-offset-4 hover:underline";

type Status = { kind: "working" } | { kind: "done" } | { kind: "failed"; message: string };

/** Opened from the emailed link: confirms the address. Works without logging in. */
export function VerifyEmailPage() {
  const { t } = useTranslation();
  const token = useLinkToken();
  const { state, updateUser } = useAuth();
  const [status, setStatus] = useState<Status>(() =>
    token ? { kind: "working" } : { kind: "failed", message: t("This link is invalid or has expired. Please request a new one.") },
  );
  const started = useRef(false);
  const loggedInUser = state.status === "authenticated" ? state.user : null;

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    accountsApi
      .confirmEmail(token)
      .then(() => setStatus({ kind: "done" }))
      .catch((err: unknown) => setStatus({ kind: "failed", message: describeError(err).text }));
  }, [token]);

  // Keep the header and account page in step once the address is confirmed.
  useEffect(() => {
    if (status.kind === "done" && loggedInUser && !loggedInUser.email_verified) {
      updateUser({ ...loggedInUser, email_verified: true });
    }
  }, [status.kind, loggedInUser, updateUser]);

  if (status.kind === "working") {
    return (
      <AccountLayout title={t("Confirming your email…")}>
        <p role="status" className="text-slate-600">
          {t("One moment.")}
        </p>
      </AccountLayout>
    );
  }

  if (status.kind === "done") {
    return (
      <AccountLayout title={t("Email confirmed")}>
        <p role="status" className="text-slate-700">
          {t("Thank you. Your email address is confirmed.")}
        </p>
        <Link to={loggedInUser ? "/account" : "/login"} className={`mt-6 inline-block ${LINK}`}>
          {loggedInUser ? t("Go to your account") : t("Log in")}
        </Link>
      </AccountLayout>
    );
  }

  return (
    <AccountLayout title={t("Link not valid")}>
      <p role="alert" className="text-slate-700">
        {status.message}
      </p>
      <p className="mt-4 text-sm text-slate-600">
        {t("To get a new confirmation link, try to log in: you will be offered one.")}
      </p>
      <Link to={loggedInUser ? "/account" : "/login"} className={`mt-6 inline-block ${LINK}`}>
        {loggedInUser ? t("Go to your account") : t("Log in")}
      </Link>
    </AccountLayout>
  );
}
