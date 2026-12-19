import { defineConfig, devices } from "@playwright/test";

/**
 * Two kinds of end-to-end tests:
 * - e2e/*.spec.ts answer the API with page.route fakes and need no backend.
 * - e2e/journeys/ run the real backend against a dedicated PostgreSQL database
 *   (E2E_DATABASE_URL, never dev or production data). Without that variable the
 *   journeys project is left out and only the fake-backend tests run. Photo steps
 *   also need S3-compatible storage (E2E_S3_ENDPOINT_URL, E2E_S3_ACCESS_KEY_ID,
 *   E2E_S3_SECRET_ACCESS_KEY; SeaweedFS in CI).
 *
 * Own ports (5174 web, 8001 API) so a running dev server is never reused by mistake.
 */
const WEB_PORT = 5174;
const API_PORT = 8001;
const e2eDatabaseUrl = process.env.E2E_DATABASE_URL;
// Photo storage for the journeys (SeaweedFS in CI). Without it, the journeys skip their photo steps.
const e2eStorage: Record<string, string> = process.env.E2E_S3_ENDPOINT_URL
  ? {
      S3_ENDPOINT_URL: process.env.E2E_S3_ENDPOINT_URL,
      S3_ACCESS_KEY_ID: process.env.E2E_S3_ACCESS_KEY_ID ?? "",
      S3_SECRET_ACCESS_KEY: process.env.E2E_S3_SECRET_ACCESS_KEY ?? "",
      S3_BUCKET: "mufta-e2e",
    }
  : {};

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  globalSetup: e2eDatabaseUrl ? "./e2e/journeys/global-setup.ts" : undefined,
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      testIgnore: "journeys/**",
      use: { ...devices["Desktop Chrome"] },
    },
    ...(e2eDatabaseUrl
      ? [
          {
            name: "journeys",
            testMatch: "journeys/**/*.spec.ts",
            use: {
              ...devices["Desktop Chrome"],
              // A fixed spot in central Baku for "Use my location".
              geolocation: { latitude: 40.4093, longitude: 49.8671 },
              permissions: ["geolocation"],
            },
          },
        ]
      : []),
  ],
  webServer: [
    ...(e2eDatabaseUrl
      ? [
          {
            command: `uv run uvicorn app.main:app --port ${API_PORT}`,
            cwd: "../backend",
            url: `http://localhost:${API_PORT}/api/v1/health`,
            reuseExistingServer: false,
            env: {
              DATABASE_URL: e2eDatabaseUrl,
              ENVIRONMENT: "ci",
              // Never the developer's SMTP settings from backend/.env: tests send no real email.
              EMAIL_BACKEND: "console",
              ALLOWED_ORIGINS: JSON.stringify([`http://localhost:${WEB_PORT}`]),
              ...e2eStorage,
            },
          },
        ]
      : []),
    {
      // --bypass-lock: Vite otherwise refuses to start while a normal dev server runs.
      command: `npm run dev -- --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      env: { VITE_API_PROXY_TARGET: `http://localhost:${API_PORT}` },
    },
  ],
});
