import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { fileURLToPath } from "node:url";

/**
 * Prepares the journeys' database: migrates it, creates one verified garage
 * (with its owner account) through the operator CLI, the same way a real garage
 * is onboarded, and an admin account (also CLI-only). Names are unique per run, so runs never collide and no cleanup
 * is needed. Details reach the tests through process.env.
 */
const backendDir = fileURLToPath(new URL("../../../backend", import.meta.url));

function backend(args: string[], input?: string): string {
  return execFileSync("uv", ["run", ...args], {
    cwd: backendDir,
    env: { ...process.env, DATABASE_URL: process.env.E2E_DATABASE_URL, ENVIRONMENT: "ci" },
    input,
    encoding: "utf8",
    stdio: ["pipe", "pipe", "inherit"],
  });
}

export default function globalSetup() {
  backend(["alembic", "upgrade", "head"]);
  if (process.env.E2E_S3_ENDPOINT_URL) {
    execFileSync("uv", ["run", "python", "-m", "app.modules.media.cli", "ensure-bucket"], {
      cwd: backendDir,
      env: {
        ...process.env,
        DATABASE_URL: process.env.E2E_DATABASE_URL,
        S3_ENDPOINT_URL: process.env.E2E_S3_ENDPOINT_URL,
        S3_ACCESS_KEY_ID: process.env.E2E_S3_ACCESS_KEY_ID,
        S3_SECRET_ACCESS_KEY: process.env.E2E_S3_SECRET_ACCESS_KEY,
        S3_BUCKET: "mufta-e2e",
      },
      stdio: ["ignore", "pipe", "inherit"],
    });
  }

  const run = `${Date.now().toString(36)}${randomBytes(2).toString("hex")}`;
  const name = `E2E Brakes ${run}`;
  const email = `garage-${run}@e2e.mufta.az`;
  const password = `E2e-${randomBytes(12).toString("base64url")}`;

  const created = backend(
    [
      "python", "-m", "app.modules.garages.cli", "create-garage",
      "--name", name, "--city", "Bakı", "--address", "Test küçəsi 1", "--district", "Nəsimi",
      "--lat", "40.4093", "--lon", "49.8671",
      "--owner-email", email, "--owner-name", "Elvin Garage", "--password-stdin",
    ],
    `${password}\n`,
  );
  const slug = /Garage created[^:]*: (\S+)/.exec(created)?.[1];
  if (!slug) throw new Error(`Could not read the garage slug from: ${created}`);

  backend(["python", "-m", "app.modules.garages.cli", "set-services", "--slug", slug, "--categories", "BRAKES"]);
  backend(["python", "-m", "app.modules.garages.cli", "verify-garage", "--slug", slug]);

  const adminEmail = `admin-${run}@e2e.mufta.az`;
  const adminPassword = `E2e-${randomBytes(12).toString("base64url")}`;
  backend(
    [
      "python", "-m", "app.modules.accounts.cli", "create-admin",
      "--email", adminEmail, "--full-name", "Leyla Admin", "--password-stdin",
    ],
    `${adminPassword}\n`,
  );

  process.env.E2E_ADMIN_EMAIL = adminEmail;
  process.env.E2E_ADMIN_PASSWORD = adminPassword;
  process.env.E2E_GARAGE_NAME = name;
  process.env.E2E_GARAGE_EMAIL = email;
  process.env.E2E_GARAGE_PASSWORD = password;
}
