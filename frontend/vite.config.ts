import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  // Pre-bundle the lazily loaded map libraries; otherwise the dev server finds
  // them on first use of the map and reloads the page mid-session.
  optimizeDeps: { include: ["leaflet", "react-leaflet"] },
  server: {
    // Lets peers open the dev server through a Cloudflare quick tunnel
    // (README "Share the dev version"). Vite refuses other host names, which
    // protects against DNS-rebinding attacks; keep this list narrow.
    allowedHosts: [".trycloudflare.com"],
    // In development the API is reached through this proxy, so the browser
    // sees one origin and no CORS configuration is needed.
    proxy: { "/api": process.env.VITE_API_PROXY_TARGET ?? "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/setup.ts"],
  },
});
