import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  timeout: 45_000,
  fullyParallel: true,
  workers: 2,
  reporter: [["list"]],
  use: { baseURL: "http://localhost:5199", trace: "retain-on-failure" },
  webServer: { command: "npm run preview", url: "http://localhost:5199", reuseExistingServer: true, timeout: 60_000 },
});
