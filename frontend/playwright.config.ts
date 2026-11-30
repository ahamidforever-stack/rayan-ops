import { defineConfig } from "@playwright/test";

// Starts the real backend (fresh sqlite file, fake data, test mode) and the frontend.
// Locally with system Chrome: PW_CHANNEL=chrome npx playwright test
export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  retries: 0,
  use: { baseURL: "http://localhost:5173", channel: process.env.PW_CHANNEL || undefined },
  webServer: [
    {
      command:
        "rm -f e2e.db && alembic upgrade head && python -m app.seed && uvicorn app.main:app --port 8000",
      cwd: "../backend",
      env: {
        ENV: "test",
        DATABASE_URL: "sqlite:///./e2e.db",
        EMAIL_PROVIDER: "memory",
        SECRET_KEY: "e2e-only",
        SEED_PASSWORD: "E2e-Password-2026",
      },
      url: "http://localhost:8000/healthz",
      reuseExistingServer: false,
      timeout: 60_000,
    },
    { command: "npm run dev -- --port 5173", url: "http://localhost:5173", reuseExistingServer: false },
  ],
});
