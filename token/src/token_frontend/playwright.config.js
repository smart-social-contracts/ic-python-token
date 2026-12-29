import { defineConfig } from "@playwright/test";

// Against the page scripts/run_page_tests.sh serves (PAGE_URL), with a video of every test in test-results/.
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 90_000,
  expect: { timeout: 20_000 },
  reporter: "list",
  use: {
    baseURL: process.env.PAGE_URL,
    viewport: { width: 1280, height: 900 },
    video: { mode: "on", size: { width: 1280, height: 900 } },
    launchOptions: { slowMo: Number(process.env.SLOW_MO || 0) },
  },
});
