/** Small pieces shared by the admin pages. */

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { N_ } from "@/i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { FormError } from "@/features/accounts/FormField";
import { TextAreaField } from "@/features/repairs/ui";
import { cn } from "@/lib/utils";

import type { VerificationStatus } from "./api";
import { describeAdminError } from "./errors";

const VERIFICATION: Record<VerificationStatus, { label: string; tone: string }> = {
  PENDING: { label: N_("Pending"), tone: "bg-amber-100 text-amber-900" },
  VERIFIED: { label: N_("Verified"), tone: "bg-emerald-100 text-emerald-800" },
  SUSPENDED: { label: N_("Suspended"), tone: "bg-red-100 text-red-800" },
};

/** Status as text (never colour alone). */
export function Badge({ label, tone }: { label: string; tone: string }) {
  return <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold", tone)}>{label}</span>;
}

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  const { t } = useTranslation();
  const { label, tone } = VERIFICATION[status];
  return <Badge label={t(label)} tone={tone} />;
}

export const VERIFICATION_LABELS: Record<VerificationStatus, string> = {
  PENDING: VERIFICATION.PENDING.label,
  VERIFIED: VERIFICATION.VERIFIED.label,
  SUSPENDED: VERIFICATION.SUSPENDED.label,
};

/** A dialog that asks for a reason (kept in the audit log) before a serious action. */
export function ReasonDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  busyLabel,
  onConfirm,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  confirmLabel: string;
  busyLabel: string;
  /** Throws to show the error in the dialog; resolves to close it. */
  onConfirm: (reason: string) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await onConfirm(reason.trim());
      setReason("");
      onOpenChange(false);
    } catch (err) {
      setError(describeAdminError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription>{description}</DialogDescription>
        <TextAreaField
          label={t("Reason")}
          hint={t("At least 3 characters. Kept in the audit log.")}
          rows={3}
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <FormError message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {t("Cancel")}
          </Button>
          <Button variant="destructive" disabled={busy || reason.trim().length < 3} onClick={() => void confirm()}>
            {busy ? busyLabel : confirmLabel}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
