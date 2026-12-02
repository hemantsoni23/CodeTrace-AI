import assert from 'node:assert/strict';
import { chmod, mkdtemp, mkdir, realpath, rm, symlink, writeFile } from 'node:fs/promises';
import { createServer, IncomingMessage, ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import test, { TestContext } from 'node:test';
import { BackendClient } from '../src/backendClient';
import { readToken, serviceAddress } from '../src/credentials';
import { reviewJob } from './reviewFixture';
import { comparisonFixture } from './comparisonFixture';

const id = '11111111-1111-4111-8111-111111111111';
const instance = '22222222-2222-4222-8222-222222222222';
const hash = 'a'.repeat(64);
const token = 't'.repeat(43);

async function fixture(t: TestContext) {
  const directory = await mkdtemp(path.join(os.tmpdir(), 'codetrace-http-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  await chmod(directory, 0o700);
  const root = await realpath(directory);
  const tokenFile = path.join(root, 'access.token');
  await writeFile(tokenFile, `${token}\n`, { mode: 0o600 });
  const repository = { id, root, name: 'Fixture', exclusions: [], limits: {
    max_files: 20, max_file_bytes: 524288, max_context_bytes: 204800,
  }, branch: 'main', head: null, is_active: true, created_at: '', updated_at: '' };
  const snapshot = (scope: string) => ({ repository_id: id, scope, snapshot_hash: hash,
    base_ref: null, captured_at: '', limits: repository.limits, limitations: [], untracked: ['space & name.py'], files: [] });
  let status = { api_version: 1, instance_id: instance, capabilities: ['repositories', 'changes', 'reviews', 'jobs', 'history', 'feedback', 'retention', 'local_model', 'search', 'context', 'provenance', 'adapter_inspection', 'comparison'] };
  const received: { method?: string; url?: string; authorization?: string }[] = [];
  let handler: ((request: IncomingMessage, response: ServerResponse) => boolean) | undefined;
  const server = createServer((request, response) => {
    received.push({ method: request.method, url: request.url, authorization: request.headers.authorization });
    if (handler?.(request, response)) return;
    response.setHeader('Content-Type', 'application/json');
    const url = new URL(request.url!, 'http://127.0.0.1');
    let payload: unknown;
    if (url.pathname.endsWith('/health')) payload = { service: 'codetrace', status: 'ready', api_version: 1 };
    else if (url.pathname.endsWith('/status')) payload = status;
    else if (url.pathname.endsWith('/repositories')) payload = { items: [repository], total: 1, limit: 100, offset: 0 };
    else if (url.pathname.endsWith('/changes') || url.pathname.endsWith('/diff')) payload = snapshot(url.searchParams.get('scope')!);
    else payload = repository;
    response.end(JSON.stringify(payload));
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  t.after(() => { server.closeAllConnections(); return new Promise<void>(resolve => server.close(() => resolve())); });
  const address = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  const client = new BackendClient(address, tokenFile, 500);
  t.after(() => client.dispose());
  return { root, tokenFile, client, address, repository, received, snapshot,
    handle: (callback: typeof handler) => { handler = callback; },
    restart: () => { status = { ...status, instance_id: '33333333-3333-4333-8333-333333333333' }; } };
}

test('service configuration rejects foreign hosts, credentials, redirects in URLs and normalised aliases', () => {
  assert.equal(serviceAddress('http://127.0.0.1:8765').origin, 'http://127.0.0.1:8765');
  for (const value of ['https://127.0.0.1:8765', 'http://localhost:8765', 'http://127.1:8765', 'http://2130706433:8765',
    'http://user:secret@127.0.0.1:8765', 'http://127.0.0.1:8765/api', 'http://127.0.0.1:8765/?token=secret', 'http://127.0.0.1:80']) {
    assert.throws(() => serviceAddress(value), /loopback|exact/);
  }
});

test('private token reader rejects loose permissions, symlinks, malformed and oversized files', async t => {
  const f = await fixture(t);
  assert.equal(await readToken(f.tokenFile), token);
  await chmod(f.tokenFile, 0o644);
  await assert.rejects(readToken(f.tokenFile), /safely read/);
  await chmod(f.tokenFile, 0o600);
  const link = path.join(f.root, 'link.token'); await symlink(f.tokenFile, link);
  await assert.rejects(readToken(link), /safely read/);
  await chmod(f.root, 0o755);
  await assert.rejects(readToken(f.tokenFile), /safely read/);
  await chmod(f.root, 0o700);
  for (const value of ['not-a-token', 'x'.repeat(4097)]) {
    await writeFile(f.tokenFile, value);
    await assert.rejects(readToken(f.tokenFile), /safely read/);
  }
  await assert.rejects(readToken('relative.token'), /absolute/);
});

test('reads registered metadata with bearer proof only on API calls and never changes shared selection', async t => {
  const f = await fixture(t);
  assert.equal((await f.client.connect(f.root)).id, id);
  const result = await f.client.refresh();
  assert.equal(result.staged.snapshot_hash, hash);
  assert.equal(result.unstaged.scope, 'unstaged');
  assert.equal(f.received[0].authorization, undefined);
  assert.ok(f.received.slice(1).every(request => request.authorization === `Bearer ${token}`));
  assert.ok(f.received.every(request => request.method === 'GET' && !request.url?.includes(token)));
});

test('registration lookup paginates and requires an exact canonical workspace root', async t => {
  const f = await fixture(t);
  f.handle((request, response) => {
    if (!request.url?.includes('/repositories?')) return false;
    response.setHeader('Content-Type', 'application/json');
    const items = request.url.includes('offset=0') ? Array.from({ length: 100 }, () => ({ ...f.repository, root: '/another-root' })) : [f.repository];
    response.end(JSON.stringify({ items, total: 101 })); return true;
  });
  assert.equal((await f.client.connect(f.root)).id, id);
  assert.ok(f.received.some(request => request.url?.includes('offset=100')));
  const child = path.join(f.root, 'child'); await mkdir(child);
  const other = new BackendClient(f.address, f.tokenFile); t.after(() => other.dispose());
  await assert.rejects(other.connect(child), error => (error as { code: string }).code === 'REPOSITORY_NOT_REGISTERED');
});

test('incompatible health/status and malformed snapshot structures are rejected', async t => {
  const f = await fixture(t);
  f.handle((request, response) => {
    if (!request.url?.endsWith('/health')) return false;
    response.setHeader('Content-Type', 'application/json'); response.end('{"api_version":2}'); return true;
  });
  await assert.rejects(f.client.connect(f.root), /compatible CodeTrace/);
  f.handle(undefined);
  await f.client.connect(f.root);
  f.handle((request, response) => {
    if (!request.url?.includes('/changes?')) return false;
    response.setHeader('Content-Type', 'application/json'); response.end('{"files":"bad"}'); return true;
  });
  await assert.rejects(f.client.refresh(), /invalid or incompatible/);
});

test('stale errors are actionable and response-supplied secret text is never echoed', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  f.handle((request, response) => {
    if (!request.url?.includes('/diff?')) return false;
    response.writeHead(409, { 'Content-Type': 'application/json' });
    response.end(JSON.stringify({ error: { code: 'SNAPSHOT_CHANGED', message: token } })); return true;
  });
  await assert.rejects(f.client.diff('staged', hash), error => {
    assert.ok(!(error as Error).message.includes(token));
    return (error as { code: string }).code === 'SNAPSHOT_CHANGED';
  });
});

test('selected untracked paths are encoded and a restarted backend requires explicit reconnect', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  await f.client.diff('untracked', undefined, 'space & name.py');
  const request = f.received.find(request => request.url?.includes('/diff?'))!;
  const url = new URL(request.url!, f.address);
  assert.deepEqual(url.searchParams.getAll('path'), ['space & name.py']);
  f.restart();
  await assert.rejects(f.client.refresh(), error => (error as { code: string }).code === 'SERVICE_RESTARTED');
  const fresh = new BackendClient(f.address, f.tokenFile); t.after(() => fresh.dispose());
  await fresh.connect(f.root); await fresh.refresh();
});

test('redirects, invalid JSON and oversized responses fail without following or logging them', async t => {
  const f = await fixture(t);
  for (const mode of ['redirect', 'json', 'size']) {
    f.handle((_request, response) => {
      if (mode === 'redirect') { response.writeHead(302, { Location: 'https://example.test' }); response.end(); }
      else { response.setHeader('Content-Type', 'application/json'); response.end(mode === 'json' ? 'not JSON' : 'x'.repeat(4 * 1024 * 1024 + 1)); }
      return true;
    });
    await assert.rejects(f.client.connect(f.root), /redirected|unreadable JSON|exceeds 4 MiB/);
  }
});

test('timeout and dispose cancel requests without requesting backend shutdown', async t => {
  const f = await fixture(t);
  f.handle(() => true);
  const short = new BackendClient(f.address, f.tokenFile, 30); t.after(() => short.dispose());
  await assert.rejects(short.connect(f.root), /timed out/);
  const pending = f.client.connect(f.root);
  setImmediate(() => f.client.dispose());
  await assert.rejects(pending, error => (error as { code: string }).code === 'REQUEST_CANCELLED');
  assert.ok(!f.received.some(request => request.url?.includes('/stop')));
});

test('authentication failures expose safe reconnect guidance instead of credential-bearing response text', async t => {
  const f = await fixture(t);
  f.handle((request, response) => {
    if (!request.url?.endsWith('/status')) return false;
    response.writeHead(401, { 'Content-Type': 'application/json' });
    response.end(JSON.stringify({ error: { code: 'UNAUTHENTICATED', message: token } })); return true;
  });
  await assert.rejects(f.client.connect(f.root), error => {
    assert.match((error as Error).message, /Token rejected/);
    assert.ok(!(error as Error).message.includes(token));
    return (error as { code: string }).code === 'UNAUTHENTICATED';
  });
});

test('workspace aliases are revalidated before requesting another snapshot', async t => {
  const f = await fixture(t);
  const alias = path.join(f.root, 'workspace-link');
  const replacement = path.join(f.root, 'replacement');
  await mkdir(replacement); await symlink(f.root, alias);
  await f.client.connect(alias);
  await rm(alias); await symlink(replacement, alias);
  await assert.rejects(f.client.refresh(), error => (error as { code: string }).code === 'WORKSPACE_CHANGED');
});


test('review submission uses bearer/idempotency and evidence requests preserve the complete untracked selection', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  let payload: unknown, key: string | undefined;
  f.handle((request, response) => {
    if (request.url === '/api/v1/reviews') {
      key = request.headers['idempotency-key'] as string;
      let body = ''; request.setEncoding('utf8'); request.on('data', chunk => { body += chunk; });
      request.on('end', () => { payload = JSON.parse(body); response.writeHead(202, { 'Content-Type': 'application/json' }); response.end(JSON.stringify(reviewJob)); });
      return true;
    }
    if (request.url === `/api/v1/jobs/${reviewJob.id}`) {
      response.setHeader('Content-Type', 'application/json'); response.end(JSON.stringify(reviewJob)); return true;
    }
    if (request.url?.includes('/diff?')) {
      response.setHeader('Content-Type', 'application/json');
      response.end(JSON.stringify({ ...f.snapshot('untracked'), files: [{ path: 'sample.py', old_path: null, status: 'added', additions: 4, deletions: 0, skip_reason: null, hunks: [], target_hash: hash, before: '', after: 'try:\n    work()\nexcept:\n    pass\n', diff: '', added_lines: [1,2,3,4], removed_lines: [] }] })); return true;
    }
    return false;
  });
  const created = await f.client.startReview({ provider: 'deterministic', scope: 'untracked', paths: reviewJob.paths }, 'submission-key');
  assert.equal(created.id, reviewJob.id); assert.equal(key, 'submission-key');
  assert.deepEqual(payload, { provider: 'deterministic', repository_id: id, scope: 'untracked', paths: reviewJob.paths });
  const evidence = await f.client.evidence(created.id, created.result!.findings![0].id);
  assert.equal(evidence.finding.id, created.result!.findings![0].id);
  const query = new URL(f.received.find(item => item.url?.includes('/diff?'))!.url!, f.address).searchParams;
  assert.deepEqual(query.getAll('path'), reviewJob.paths); assert.equal(query.get('snapshot_hash'), hash);
});

test('cancel/retry validate the parent and send explicit POST actions with retry idempotency', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  const actions: { path: string; key: string | undefined }[] = [];
  f.handle((request, response) => {
    if (!request.url?.startsWith(`/api/v1/jobs/${reviewJob.id}`)) return false;
    const retry = request.url.endsWith('/retry');
    if (request.method === 'POST') actions.push({ path: request.url, key: request.headers['idempotency-key'] as string | undefined });
    response.writeHead(retry ? 202 : 200, { 'Content-Type': 'application/json' });
    response.end(JSON.stringify(retry ? { ...reviewJob, id: instance, status: 'queued', result: null, retry_of: reviewJob.id }
      : { ...reviewJob, status: 'cancelled', result: null }));
    return true;
  });
  assert.equal((await f.client.job(` ${reviewJob.id.toUpperCase()} `)).id, reviewJob.id);
  assert.equal((await f.client.changeJob(reviewJob.id, 'cancel')).status, 'cancelled');
  assert.equal((await f.client.changeJob(reviewJob.id, 'retry', 'retry-key')).retry_of, reviewJob.id);
  assert.deepEqual(actions, [{ path: `/api/v1/jobs/${reviewJob.id}/cancel`, key: undefined }, { path: `/api/v1/jobs/${reviewJob.id}/retry`, key: 'retry-key' }]);
  await assert.rejects(f.client.job('../jobs'), /valid review UUID/);
});


test('history filters are encoded and feedback/deletion use bounded explicit methods', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  const writes: string[] = [];
  f.handle((request, response) => {
    if (!request.url?.startsWith('/api/v1/jobs')) return false;
    response.setHeader('Content-Type', 'application/json');
    if (request.method !== 'GET') writes.push(request.method!);
    if (request.url.startsWith('/api/v1/jobs?') && request.method === 'GET') response.end(JSON.stringify({ items: [reviewJob], total: 1 }));
    else if (request.method === 'DELETE') response.end(JSON.stringify({ deleted_jobs: 1, pending_jobs: 0 }));
    else if (request.url.endsWith('/feedback')) {
      if (request.method === 'PUT') response.end(JSON.stringify({ finding_id: reviewJob.result!.findings![0].id, rating: 'useful', updated_at: '2026-11-29T00:00:00Z' }));
      else response.end(JSON.stringify({ job_id: reviewJob.id, items: [] }));
    } else response.end(JSON.stringify(reviewJob));
    return true;
  });
  await f.client.jobs({ scope: 'untracked', status: 'completed', offset: 20, created_from: '2026-01-01T00:00:00+05:30' });
  const query = new URL(f.received.find(item => item.url?.startsWith('/api/v1/jobs?'))!.url!, f.address).searchParams;
  assert.equal(query.get('created_from'), '2026-01-01T00:00:00+05:30'); assert.equal(query.get('offset'), '20');
  await f.client.setFeedback(reviewJob.id, reviewJob.result!.findings![0].id, 'useful');
  await assert.rejects(f.client.setFeedback(reviewJob.id, id, 'useful'), /Select a finding/);
  await f.client.deleteJob(reviewJob.id); await f.client.clearHistory();
  assert.deepEqual(writes, ['PUT', 'DELETE', 'DELETE']);
  assert.ok(f.received.some(item => item.url === `/api/v1/jobs?repository_id=${id}` && item.method === 'DELETE'));
});


test('model readiness uses authenticated backend POST and validates the chosen runtime identity', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  f.handle((request, response) => {
    if (request.url !== '/api/v1/providers/local-model/inspect') return false;
    assert.equal(request.method, 'POST');
    response.setHeader('Content-Type', 'application/json');
    response.end(JSON.stringify({ provider: 'local_model', state: 'ready', runtime_url: 'http://127.0.0.1:11434', runtime_version: 'fixture', selected_model: 'fixture-code:1', models: [{ name: 'fixture-code:1', digest: 'a'.repeat(64), size_bytes: 1024 }] }));
    return true;
  });
  assert.equal((await f.client.inspectModel({ runtime_url: 'http://127.0.0.1:11434', model: 'fixture-code:1', local_only: true })).state, 'ready');
  await assert.rejects(f.client.inspectModel({ runtime_url: 'https://example.test', local_only: true }), /loopback|exact/);
  await assert.rejects(f.client.inspectModel({ runtime_url: 'http://127.0.0.1:11435', local_only: true }), /invalid or incompatible/);
});

test('indexed search and source bind generation, repository, path, hash and contiguous lines', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  let badHash = false;
  let sourceText = 'def work():';
  f.handle((request, response) => {
    const url = new URL(request.url!, f.address);
    response.setHeader('Content-Type', 'application/json');
    if (url.pathname.endsWith('/search')) {
      response.end(JSON.stringify({ repository_id: id, generation_id: instance, query: url.searchParams.get('q'), kind: 'all', total: 1, limit: 20, offset: 0, freshness: 'not_checked', limitations: [], items: [{ path: 'sample.py', content_hash: hash, kind: 'symbol', symbol: 'work', line_start: 2, line_end: 3, score: 120, reasons: ['Definition match'] }] })); return true;
    }
    if (url.pathname.endsWith('/source')) {
      assert.equal(url.searchParams.get('generation_id'), instance); assert.equal(url.searchParams.get('content_hash'), hash);
      response.end(JSON.stringify({ repository_id: id, generation_id: instance, path: 'sample.py', content_hash: badHash ? 'b'.repeat(64) : hash, source_scope: 'saved_worktree', freshness: 'matched_at_read', line_start: 2, line_end: 3, lines: [{ line: 2, text: sourceText }, { line: 3, text: '    pass' }], truncated: false })); return true;
    }
    return false;
  });
  const page = await f.client.search('work & extra');
  assert.equal(page.items[0].symbol, 'work');
  assert.ok(f.received.some(item => item.url?.includes('q=work+%26+extra')));
  const input = { generation_id: instance, path: 'sample.py', content_hash: hash, line_start: 2, line_end: 3 };
  assert.equal((await f.client.indexedSource(input)).lines[0].line, 2);
  badHash = true; await assert.rejects(f.client.indexedSource(input), /invalid or incompatible/);
  badHash = false;
  await assert.rejects(f.client.indexedSource({ ...input, line_end: 2 }), /invalid or incompatible/);
  sourceText = 'x'.repeat(32769);
  await assert.rejects(f.client.indexedSource(input), /invalid or incompatible/);
  const before = f.received.filter(item => item.url?.includes('/source?')).length;
  await assert.rejects(f.client.indexedSource({ ...input, path: '../outside.py' }), /invalid or incompatible/);
  assert.equal(f.received.filter(item => item.url?.includes('/source?')).length, before);
});

test('source labels accept 201 and bind returned metadata to the exact submitted target', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  let wrongTarget = false;
  f.handle((request, response) => {
    if (request.url !== '/api/v1/provenance/labels' || request.method !== 'POST') return false;
    let body = ''; request.on('data', chunk => { body += chunk; });
    request.on('end', () => {
      const input = JSON.parse(body); assert.equal(input.repository_id, id); assert.equal(input.label, 'user_labelled_ai');
      response.statusCode = 201; response.setHeader('Content-Type', 'application/json');
      response.end(JSON.stringify({ ...input, paths: [], range: null, id: instance, snapshot_hash: wrongTarget ? 'b'.repeat(64) : input.snapshot_hash, content_hash: hash, created_at: '2026-12-01T00:00:00Z', source: 'user_action' }));
    });
    return true;
  });
  const input = { scope: 'unstaged' as const, snapshot_hash: hash, path: 'sample.py', label: 'user_labelled_ai' as const };
  assert.equal((await f.client.labelSource(input)).id, instance);
  wrongTarget = true; await assert.rejects(f.client.labelSource(input), /invalid or incompatible/);
});

test('saved comparison uses explicit authenticated GET, validates IDs and rejects forged result references', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  let payload = structuredClone(comparisonFixture);
  f.handle((request, response) => {
    if (!request.url?.startsWith('/api/v1/reviews/compare?')) return false;
    assert.equal(request.method, 'GET'); response.setHeader('Content-Type', 'application/json'); response.end(JSON.stringify(payload)); return true;
  });
  const result = await f.client.compareReviews(payload.baseline.id, payload.candidate.id);
  assert.equal(result.counts.persisting, 1);
  const query = new URL(f.received.at(-1)!.url!, f.address).searchParams;
  assert.equal(query.get('baseline_id'), payload.baseline.id); assert.equal(query.get('candidate_id'), payload.candidate.id);
  assert.ok(!f.received.at(-1)!.url!.includes(token));
  payload = { ...payload, counts: { ...payload.counts, persisting: 9 } };
  await assert.rejects(f.client.compareReviews(payload.baseline.id, payload.candidate.id), /does not match/);
  await assert.rejects(f.client.compareReviews(payload.baseline.id, payload.baseline.id), /distinct review UUIDs/);
});

test('comparison cancellation aborts only its read request and safe server errors do not echo response text', async t => {
  const f = await fixture(t); await f.client.connect(f.root);
  let started!: () => void; const requested = new Promise<void>(resolve => { started = resolve; });
  f.handle((request, response) => {
    if (!request.url?.startsWith('/api/v1/reviews/compare?')) return false;
    started(); response.setHeader('Content-Type', 'application/json'); return true;
  });
  const controller = new AbortController();
  const pending = f.client.compareReviews(comparisonFixture.baseline.id, comparisonFixture.candidate.id, controller.signal);
  await requested; controller.abort(); await assert.rejects(pending, error => (error as { code: string }).code === 'REQUEST_CANCELLED');
  f.handle((request, response) => {
    if (!request.url?.startsWith('/api/v1/reviews/compare?')) return false;
    response.statusCode = 409; response.setHeader('Content-Type', 'application/json'); response.end(JSON.stringify({ error: { code: 'COMPARISON_NOT_COMPLETED', message: token } })); return true;
  });
  await assert.rejects(f.client.compareReviews(comparisonFixture.baseline.id, comparisonFixture.candidate.id), error => (error as Error).message.includes('completed results') && !(error as Error).message.includes(token));
  assert.equal((await f.client.refresh()).repository.id, id);
});
