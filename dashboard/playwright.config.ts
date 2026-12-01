import { defineConfig } from '@playwright/test';

const port = Number(process.env.CODETRACE_E2E_PORT ?? 8899);

export default defineConfig({
  testDir: './test',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  use: { baseURL: `http://127.0.0.1:${port}`, trace: 'retain-on-failure' },
  webServer: {
    command: '../backend/.venv/bin/python -u test/server.py',
    url: `http://127.0.0.1:${port}/api/v1/health`,
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5_000 },
    timeout: 120_000,
    stdout: 'pipe',
    stderr: 'pipe',
    env: { CODETRACE_E2E_PORT: String(port) },
  },
});
