import { lstat, realpath } from 'node:fs/promises';
import path from 'node:path';

export async function resolveWorkspacePath(root: string, relative: string): Promise<string> {
  if (!relative || relative.includes('\0') || path.isAbsolute(relative) ||
      relative.split(/[\\/]/).some(part => part === '..' || part === '.git')) {
    throw new Error('Invalid workspace-relative path.');
  }
  const canonical = await realpath(root);
  const candidate = path.resolve(canonical, relative);
  const rel = path.relative(canonical, candidate);
  if (rel.startsWith(`..${path.sep}`) || rel === '..' || path.isAbsolute(rel)) {
    throw new Error('Path escapes the selected workspace.');
  }
  let current = canonical;
  for (const part of rel.split(path.sep)) {
    current = path.join(current, part);
    try {
      if ((await lstat(current)).isSymbolicLink()) { throw new Error('Symbolic links are excluded.'); }
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'ENOENT') { throw error; }
    }
  }
  return candidate;
}

export function editorLine(oneBased: number, lineCount: number): number {
  if (!Number.isInteger(oneBased) || oneBased < 1 || oneBased > lineCount) {
    throw new Error('Finding line is outside the reviewed snapshot.');
  }
  return oneBased - 1;
}
