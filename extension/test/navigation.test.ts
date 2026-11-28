import assert from 'node:assert/strict';
import { mkdtemp, mkdir, rm, symlink, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { editorLine, resolveWorkspacePath } from '../src/navigation';

test('navigation confines paths to the canonical workspace and rejects symlink parents', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'codetrace-path-'));
  try {
    await writeFile(path.join(root, 'sample.py'), 'value = 1');
    await mkdir(path.join(root, 'folder'));
    await symlink(path.join(root, 'folder'), path.join(root, 'link'));
    assert.equal(path.basename(await resolveWorkspacePath(root, 'sample.py')), 'sample.py');
    for (const candidate of ['../outside.py', '/tmp/outside.py', '.git/config', 'link/missing.py', 'bad\0.py']) {
      await assert.rejects(resolveWorkspacePath(root, candidate));
    }
  } finally { await rm(root, { recursive: true, force: true }); }
});

test('snapshot line positions are one-based and bounds are validated', () => {
  assert.equal(editorLine(1, 3), 0);
  assert.equal(editorLine(3, 3), 2);
  for (const line of [0, -1, 4, 1.5, NaN]) { assert.throws(() => editorLine(line, 3)); }
});
