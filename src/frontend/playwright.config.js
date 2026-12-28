import { defineConfig, devices } from '@playwright/test';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '../..');
const e2eDbPath = path.join(rootDir, '.e2e', 'e2e_assets.db');
const backendPort = process.env.E2E_BACKEND_PORT || '18000';
const frontendPort = process.env.E2E_FRONTEND_PORT || '15173';
const backendUrl = `http://127.0.0.1:${backendPort}`;
const frontendUrl = `http://127.0.0.1:${frontendPort}`;

export default defineConfig({
  testDir: './e2e',
  testIgnore: /single-port\.spec\.js/,
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: 'list',
  use: {
    baseURL: frontendUrl,
    trace: 'on-first-retry',
    headless: true,
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command: `uv run python scripts/e2e_backend.py`,
      cwd: rootDir,
      url: `${backendUrl}/api/dashboard/summary`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        ...process.env,
        PYTHONUTF8: '1',
        APP_ENV: 'e2e',
        DEV_AUTH_BYPASS: 'true',
        ASSET_MANAGER_BACKEND_PORT: backendPort,
        ASSET_MANAGER_DB_URL: `sqlite:///${e2eDbPath}`,
        ASSET_MANAGER_MARKET_ADAPTER: 'fake',
      },
    },
    {
      command: `pnpm exec vite --port ${frontendPort} --strictPort --host 127.0.0.1`,
      cwd: __dirname,
      url: frontendUrl,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        ...process.env,
        ASSET_MANAGER_BACKEND_PORT: backendPort,
        ASSET_MANAGER_FRONTEND_PORT: frontendPort,
      },
    },
  ],
});
