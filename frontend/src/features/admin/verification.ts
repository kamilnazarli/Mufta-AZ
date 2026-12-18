import { N_ } from "@/i18n";

import type { VerificationStatus } from "./api";

export const VERIFICATION: Record<VerificationStatus, { label: string; tone: string }> = {
  PENDING: { label: N_("Pending"), tone: "bg-amber-100 text-amber-900" },
  VERIFIED: { label: N_("Verified"), tone: "bg-emerald-100 text-emerald-800" },
  SUSPENDED: { label: N_("Suspended"), tone: "bg-red-100 text-red-800" },
};

export const VERIFICATION_LABELS: Record<VerificationStatus, string> = {
  PENDING: VERIFICATION.PENDING.label,
  VERIFIED: VERIFICATION.VERIFIED.label,
  SUSPENDED: VERIFICATION.SUSPENDED.label,
};
