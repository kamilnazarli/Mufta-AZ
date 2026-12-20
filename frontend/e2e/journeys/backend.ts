import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const backendDir = fileURLToPath(new URL("../../../backend", import.meta.url));

/** Runs a backend command (e.g. the operator CLI) against the journeys' database. */
export function backend(args: string[], input?: string): string {
  return execFileSync("uv", ["run", ...args], {
    cwd: backendDir,
    env: { ...process.env, DATABASE_URL: process.env.E2E_DATABASE_URL, ENVIRONMENT: "ci" },
    input,
    encoding: "utf8",
    stdio: ["pipe", "pipe", "inherit"],
  });
}
