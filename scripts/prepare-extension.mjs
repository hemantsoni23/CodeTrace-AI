import { cp, rm } from 'node:fs/promises';

await rm(new URL('../extension/out/', import.meta.url), { recursive: true, force: true });
await rm(new URL('../extension/engine/', import.meta.url), { recursive: true, force: true });
await cp(new URL('../LICENSE', import.meta.url), new URL('../extension/LICENSE', import.meta.url));
