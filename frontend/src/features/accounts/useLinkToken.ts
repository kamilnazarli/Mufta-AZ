import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

/**
 * The one-time token from an emailed link (`/reset-password#token=…`).
 *
 * The token comes after "#", so browsers never send it to a server. It is read
 * once and then removed from the address bar, so it does not stay in history
 * or get copied along with the URL.
 */
export function useLinkToken(): string | null {
  const location = useLocation();
  const navigate = useNavigate();
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get("token"));

  useEffect(() => {
    if (location.hash) void navigate(location.pathname, { replace: true });
  }, [location.hash, location.pathname, navigate]);

  return token;
}
