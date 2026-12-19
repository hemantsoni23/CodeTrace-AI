import { defineConfig } from 'vitest/config';
import { readFileSync } from 'node:fs';

const bundledPackages = ['react', 'react-dom', 'scheduler'];

export default defineConfig({
  plugins: [{
    name: 'dependency-notices',
    generateBundle() {
      const source = bundledPackages.map(name => {
        const directory = new URL(`./node_modules/${name}/`, import.meta.url);
        const metadata = JSON.parse(readFileSync(new URL('package.json', directory), 'utf8'));
        return `${metadata.name} ${metadata.version}\n${readFileSync(new URL('LICENSE', directory), 'utf8')}`;
      }).join('\n---\n\n');
      this.emitFile({ type: 'asset', fileName: 'assets/third-party-licenses.txt', source });
    },
  }],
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
