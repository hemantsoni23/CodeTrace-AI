import assert from 'node:assert/strict';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { EngineClient } from '../src/engineClient';

async function fakeEngine(source: string, run: (client: EngineClient, launcher: string, root: string) => Promise<void>): Promise<void> {
  const root = await mkdtemp(path.join(os.tmpdir(), 'codetrace-process-'));
  const launcher = path.join(root, 'fake.py');
  const client = new EngineClient(() => {});
  try {
    await writeFile(launcher, source);
    await run(client, launcher, root);
  } finally {
    await client.stop();
    await rm(root, { recursive: true, force: true });
  }
}

const ready = 'import json, sys, time\nprint(json.dumps({"type":"ready","protocol_version":1}), flush=True)\n';

test('child process handles split lines, correlation, timeout and graceful shutdown', async () => {
  await fakeEngine(ready + `for line in sys.stdin:
    req = json.loads(line)
    if req['method'] == 'silent':
        continue
    message = json.dumps({'type':'response', 'id':req['id'], 'result':{'ok': True}})
    sys.stdout.write(message[:10]); sys.stdout.flush()
    time.sleep(0.01)
    sys.stdout.write(message[10:] + '\\n'); sys.stdout.flush()
    if req['method'] == 'engine.shutdown':
        break
`, async (client, launcher, root) => {
    await client.start('python3', launcher, root, []);
    assert.deepEqual(await client.request('health'), { ok: true });
    await assert.rejects(client.request('silent', {}, 30), /timed out/);
    await client.stop();
    assert.equal(client.running, false);
  });
});

test('incompatible protocol and malformed stdout fail startup', async () => {
  for (const source of [
    'print(\'{"type":"ready","protocol_version":99}\', flush=True)\n',
    'print("not JSON", flush=True)\n',
  ]) {
    await fakeEngine(source, async (client, launcher, root) => {
      await assert.rejects(client.start('python3', launcher, root, []));
    });
  }
});

test('process exit rejects pending requests and permits an explicit restart', async () => {
  await fakeEngine(ready + 'sys.stdin.readline()\nsys.exit(2)\n', async (client, launcher, root) => {
    await client.start('python3', launcher, root, []);
    await assert.rejects(client.request('health'), /exited/);
    assert.equal(client.running, false);
    await client.start('python3', launcher, root, []);
    assert.equal(client.running, true);
  });
});

test('missing interpreter produces setup instructions', async () => {
  await fakeEngine(ready, async (client, launcher, root) => {
    await assert.rejects(client.start('/nonexistent/codetrace-python', launcher, root, []), /Python 3.11/);
  });
});
