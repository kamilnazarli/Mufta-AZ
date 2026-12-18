import {
  startTransition,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";

import { setLanguage } from "@/i18n";
import { ApiError } from "@/shared/api/client";

import { accountsApi } from "./api";
import type { LoginInput, RegisterInput, User } from "./api";
import { AuthContext } from "./authContext";
import type { AuthState } from "./authContext";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const language = state.status === "authenticated" ? state.user.preferred_language : null;

  // A logged-in user's saved language wins over this device's choice.
  useEffect(() => {
    if (language) setLanguage(language);
  }, [language]);

  useEffect(() => {
    const controller = new AbortController();
    // The first check only settles the "loading" state: if the visitor
    // logged in or out while it was in flight, that newer state wins.
    const settle = (next: AuthState) =>
      setState((current) => (current.status === "loading" ? next : current));
    accountsApi
      .me({ signal: controller.signal })
      .then((user) => settle({ status: "authenticated", user }))
      .catch(() => {
        // 401 means "not logged in". Any other failure (API down) also
        // leaves the visitor logged out; forms show errors when used.
        if (!controller.signal.aborted) settle({ status: "anonymous" });
      });
    return () => controller.abort();
  }, []);

  const login = useCallback(async (input: LoginInput) => {
    const user = await accountsApi.login(input);
    setState({ status: "authenticated", user });
    return user;
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    const user = await accountsApi.register(input);
    setState({ status: "authenticated", user });
    return user;
  }, []);

  const logout = useCallback(async (beforeClear?: () => void) => {
    try {
      await accountsApi.logout();
    } catch (error) {
      // An already-expired session is effectively logged out.
      if (!(error instanceof ApiError) || error.status !== 401) throw error;
    }
    // React Router applies navigations as transitions; clearing the user in
    // the same transition makes both land in one render.
    startTransition(() => {
      beforeClear?.();
      setState({ status: "anonymous" });
    });
  }, []);

  const updateUser = useCallback((user: User) => {
    setState((current) => (current.status === "authenticated" ? { status: "authenticated", user } : current));
  }, []);

  const value = useMemo(
    () => ({ state, login, register, logout, updateUser }),
    [state, login, register, logout, updateUser],
  );
  return <AuthContext value={value}>{children}</AuthContext>;
}
