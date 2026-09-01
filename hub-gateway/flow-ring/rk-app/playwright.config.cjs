const { defineConfig } = require("@playwright/test");

const python = process.env.FLOW_RING_TEST_PYTHON
  || (process.platform === "win32" ? "python" : "python3");
const executablePath = process.env.FLOW_RING_BROWSER_EXECUTABLE;

module.exports = defineConfig({
  testDir: "./tests/browser",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "line",
  timeout: 10_000,
  expect: { timeout: 3_000 },
  webServer: {
    command: `${python} app.py --port 18765`,
    url: "http://127.0.0.1:18765/health",
    reuseExistingServer: false,
    timeout: 10_000,
  },
  use: {
    baseURL: "http://127.0.0.1:18765",
    browserName: "chromium",
    headless: true,
    launchOptions: executablePath ? { executablePath } : {},
  },
});

