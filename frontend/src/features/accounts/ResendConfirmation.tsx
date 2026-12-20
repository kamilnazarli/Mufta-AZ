import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";

import { accountsApi } from "./api";
import { describeError } from "./errorMessages";

/** "Send a new link" for someone who cannot log in until their email is confirmed. */
export function ResendConfirmation({ email }: { email: string }) {
  const { t } = useTranslation();
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  async function resend() {
    setError(null);
    setState("sending");
    try {
      await accountsApi.resendVerificationEmail(email.trim());
      setState("sent");
    } catch (err) {
      setError(describeError(err).text);
      setState("idle");
    }
  }

  if (state === "sent") {
    return (
      <p role="status" className="text-sm text-emerald-700">
        {t("We sent a new link. Check your email.")}
      </p>
    );
  }
  return (
    <div className="grid gap-2">
      <Button type="button" variant="outline" onClick={() => void resend()} disabled={state === "sending"}>
        {state === "sending" ? t("Sending…") : t("Send a new confirmation link")}
      </Button>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}
