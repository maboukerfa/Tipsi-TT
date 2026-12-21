import { defineConfig, devices } from "@playwright/test";

/**
 * Drives the whole stack in a browser. It must already run:
 *
 *   DEMO=1 docker compose up --build
 */
export default defineConfig({
  testDir: "e2e",

  // A settle can wait for a lost webhook's retries: see e2e/tip.spec.ts.
  timeout: 60_000,

  // A forgotten test.only would skip the others in CI.
  forbidOnly: !!process.env.CI,

  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
  },

  // Customers pay from their phone.
  projects: [{ name: "phone", use: { ...devices["Pixel 7"] } }],
});
