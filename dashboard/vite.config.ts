import { defineConfig } from 'vitest/config';

export default defineConfig({
  build: {
    outDir: '../backend/src/codetrace_backend/dashboard_dist',
    emptyOutDir: true,
    sourcemap: false,
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    restoreMocks: true,
    setupFiles: ['./src/testSetup.ts'],
  },
});
