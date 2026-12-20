/** Accounts API calls and types (mirrors backend accounts schemas). */

import type { Language } from "@/i18n";
import { apiGet, apiPatch, apiPost } from "@/shared/api/client";

export type { Language } from "@/i18n";
export type Role = "CUSTOMER" | "GARAGE_STAFF" | "ADMIN";

export type User = {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  preferred_language: Language;
  created_at: string;
  email_verified: boolean;
};

export type RegisterInput = {
  email: string;
  password: string;
  full_name: string;
  preferred_language?: Language;
};

export type LoginInput = {
  email: string;
  password: string;
};

export const accountsApi = {
  me: (init?: RequestInit) => apiGet<User>("/auth/me", init),
  register: (input: RegisterInput) => apiPost<void>("/auth/register", input),
  login: (input: LoginInput) => apiPost<User>("/auth/login", input),
  logout: () => apiPost<void>("/auth/logout"),
  updateMe: (changes: { preferred_language?: Language }) => apiPatch<User>("/users/me", changes),
  requestPasswordReset: (email: string) => apiPost<void>("/auth/password-reset/request", { email }),
  confirmPasswordReset: (token: string, new_password: string) =>
    apiPost<void>("/auth/password-reset/confirm", { token, new_password }),
  /** A new confirmation link without logging in; the answer is the same for any address. */
  resendVerificationEmail: (email: string) =>
    apiPost<void>("/auth/email-verification/resend", { email }),
  sendVerificationEmail: () => apiPost<void>("/auth/email-verification/send"),
  confirmEmail: (token: string) => apiPost<void>("/auth/email-verification/confirm", { token }),
};

/** Password length rule, mirrored from the backend for instant feedback. */
export const PASSWORD_MIN_LENGTH = 10;
export const PASSWORD_MAX_LENGTH = 128;
