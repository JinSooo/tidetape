import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.spec.ts",
  timeout: 45000,
  workers: 2,
  use: {
    browserName: "chromium",
    locale: "en-US",
    viewport: { width: 1360, height: 820 },
    reducedMotion: "reduce",
    screenshot: "only-on-failure",
  },
  reporter: "line",
});
