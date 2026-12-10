import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  timeout: 180_000,
  workers: 1,
  use: { baseURL: process.env.STUDIO_TEST_URL || 'http://127.0.0.1:8765', channel: process.env.STUDIO_BROWSER || undefined },
  webServer: process.env.STUDIO_EXISTING_SERVER ? undefined : {
    command: (process.env.STUDIO_PYTHON || 'python') + ' -B studio_api.py',
    cwd: '..',
    url: 'http://127.0.0.1:8765/',
    timeout: 20_000,
  },
});
