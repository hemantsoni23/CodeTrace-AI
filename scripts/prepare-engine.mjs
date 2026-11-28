import { cp, mkdir, rm } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const destination = fileURLToPath(new URL('../extension/engine/', import.meta.url));
await rm(destination, { recursive: true, force: true });
await mkdir(destination, { recursive: true });
await cp(new URL('../engine/src/codetrace/', import.meta.url), new URL('../extension/engine/codetrace/', import.meta.url), {
  recursive: true,
  filter: (source) => !source.includes('__pycache__') && !source.endsWith('.pyc'),
});
await cp(new URL('../engine/launcher.py', import.meta.url), new URL('../extension/engine/launcher.py', import.meta.url));
await cp(new URL('../LICENSE', import.meta.url), new URL('../extension/LICENSE', import.meta.url));
