import { createContext, useContext } from "react";

import type { LoginInput, RegisterInput, User } from "./api";

/**
 * Who is logged in, learned from GET /auth/me. The session itself lives in an
 * HttpOnly cookie the page cannot read; this context only mirrors the server.
 * Hiding UI based on it is convenience, not security: the API enforces access.
 */
export type AuthState =
  | { status: "loading" }
  | { status: "anonymous" }
  | { status: "authenticated"; user: User };

export type AuthContextValue = {
  state: AuthState;
  login: (input: LoginInput) => Promise<User>;
  /** Creates the account; it can log in only after confirming its email. */
  register: (input: RegisterInput) => Promise<void>;
  /** Ends the session. `beforeClear` runs in the same update that clears the
   * user (e.g. navigate away), so protected pages never see a logged-out state. */
  logout: (beforeClear?: () => void) => Promise<void>;
  /** Replaces the user after an account change (e.g. the language). */
  updateUser: (user: User) => void;
};

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
