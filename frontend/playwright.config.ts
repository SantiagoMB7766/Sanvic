import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  workers: 1,
  use: {
    ...devices['Desktop Chrome'],
    baseURL: 'http://127.0.0.1:15173',
    trace: 'off', // Credentials must not appear in reports or traces.
  },
  webServer: {
    command: 'npm run dev -- --port 15173',
    env: { SANVIC_BACKEND_PORT: '18080' },
    url: 'http://127.0.0.1:15173/',
    reuseExistingServer: false,
  },
})
