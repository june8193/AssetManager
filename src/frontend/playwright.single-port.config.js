import { defineConfig, devices } from '@playwright/test';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '../..');
const e2eDbPath = path.join(rootDir, '.e2e', 'e2e_single_port_assets.db');
const distDir = path.join(__dirname, 'dist');
const singlePort = process.env.E2E_SINGLE_PORT || '18001';
const baseUrl = `http://127.0.0.1:${singlePort}`;

export default defineConfig({
  testDir: './e2e',
  testMatch: /single-port\.spec\.js/,
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: 'list',
  use: {
    baseURL: baseUrl,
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
      url: `${baseUrl}/api/dashboard/summary`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        ...process.env,
        PYTHONUTF8: '1',
        APP_ENV: 'e2e',
        DEV_AUTH_BYPASS: 'true',
        ASSET_MANAGER_BACKEND_PORT: singlePort,
        ASSET_MANAGER_DB_URL: `sqlite:///${e2eDbPath}`,
        ASSET_MANAGER_MARKET_ADAPTER: 'fake',
        ASSET_MANAGER_FRONTEND_DIST: distDir,
      },
    },
  ],
});
