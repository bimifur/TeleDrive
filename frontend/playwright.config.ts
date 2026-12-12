import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 40000,
  use: {
    baseURL: "http://127.0.0.1:8987",
    viewport: { width: 1366, height: 845 },
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "..\\backend\\.venv\\Scripts\\python.exe ../tests/browser.py",
    url: "http://127.0.0.1:8987/",
  },
});
