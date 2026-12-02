import assert from 'node:assert/strict';
import { writeFile } from 'node:fs/promises';
import path from 'node:path';
import test from 'node:test';
import { BackendClient } from '../src/backendClient';
import { BackendFixture, jsonRequest } from './backendFixture';

test('actual backend shares cookie/editor identities and fingerprints across reconnect, restart and removal', async () => {
  const fixture = new BackendFixture();
  let client: BackendClient | undefined;
  try {
    await fixture.initialise();
    client = new BackendClient(fixture.address, fixture.tokenFile);
    const repository = await client.connect(fixture.workspace);
    assert.equal(repository.id, fixture.repositoryId);
    const adapters = await client.adapters();
    assert.equal(adapters.items[0].state, 'capture_not_validated');
    assert.equal(adapters.items[0].enabled, false);
    const result = await client.refresh();
    const headers = await fixture.browserHeaders();
    for (const scope of ['staged', 'unstaged'] as const) {
      const browser = await jsonRequest(fixture.address, `/api/v1/repositories/${repository.id}/changes?scope=${scope}`, 'GET', headers);
      assert.equal(browser.status, 200);
      assert.equal(browser.body.repository_id, result[scope].repository_id);
      assert.equal(browser.body.snapshot_hash, result[scope].snapshot_hash);
      const diff = await client.diff(scope, result[scope].snapshot_hash);
      assert.equal(diff.files.find(file => file.path === 'sample.py')?.after, scope === 'staged' ? 'value = 1\n' : 'value = 2\n');
    }
    await writeFile(path.join(fixture.workspace, 'sample.py'), 'value = 4\n');
    await assert.rejects(client.diff('unstaged', result.unstaged.snapshot_hash), error => (error as { code: string }).code === 'SNAPSHOT_CHANGED');
    client.dispose();
    assert.equal((await jsonRequest(fixture.address, '/api/v1/health')).status, 200, 'disconnect does not stop the service');
    client = new BackendClient(fixture.address, fixture.tokenFile);
    await client.connect(fixture.workspace);
    const source = 'try:\n    work()\nexcept:\n    pass\n';
    await writeFile(path.join(fixture.workspace, 'sample.py'), source);
    const submitted = await jsonRequest(fixture.address, '/api/v1/reviews', 'POST', headers, { repository_id: repository.id, scope: 'unstaged' });
    assert.equal(submitted.status, 202);
    let job = await client.job(submitted.body.id);
    const deadline = Date.now() + 5000;
    while (['queued', 'running'].includes(job.status) && Date.now() < deadline) {
      await new Promise(resolve => setTimeout(resolve, 50)); job = await client.job(job.id);
    }
    assert.equal(job.status, 'completed'); assert.equal(job.result?.findings?.length, 1);
    const findingId = job.result!.findings![0].id;
    assert.equal((await client.evidence(job.id, findingId)).file.after, source);
    assert.ok((await client.jobs()).items.some(item => item.id === job.id));
    await client.setFeedback(job.id, findingId, 'useful');
    assert.equal((await jsonRequest(fixture.address, `/api/v1/jobs/${job.id}/feedback`, 'GET', headers)).body.items[0].rating, 'useful');
    await client.retention({ max_age_days: null, max_terminal_jobs: null });
    const provenance = await client.provenance('unstaged', [], job.snapshot_hash);
    assert.equal(provenance.files.find(file => file.path === 'sample.py')?.source_attribution, 'unknown');
    const sourceLabel = await client.labelSource({ scope: 'unstaged', snapshot_hash: provenance.snapshot_hash, path: 'sample.py', label: 'user_labelled_ai', range: null });
    let comparedRun = await client.startReview({ provider: 'deterministic', scope: 'staged', paths: [], snapshot_hash: null }, 'comparison-integration');
    const comparedDeadline = Date.now() + 30000;
    while (['queued', 'running'].includes(comparedRun.status) && Date.now() < comparedDeadline) {
      await new Promise(resolve => setTimeout(resolve, 50)); comparedRun = await client.job(comparedRun.id);
    }
    assert.equal(comparedRun.status, 'completed');
    const comparison = await client.compareReviews(job.id, comparedRun.id);
    assert.equal(comparison.counts.resolved, 1);
    assert.equal(comparison.baseline.result!.findings![0].source_attribution, 'unknown', 'self-reports do not rewrite review comparison attribution');
    const browserLabels = await jsonRequest(fixture.address, `/api/v1/repositories/${repository.id}/provenance/labels`, 'GET', headers);
    assert.equal(browserLabels.body.items[0].id, sourceLabel.id);
    await fixture.stop(); await fixture.start();
    await assert.rejects(client.refresh(), error => (error as { code: string }).code === 'SERVICE_RESTARTED');
    assert.equal((await jsonRequest(fixture.address, '/api/v1/status', 'GET', headers)).status, 401, 'restart revokes browser sessions');
    client.dispose(); client = new BackendClient(fixture.address, fixture.tokenFile);
    assert.equal((await client.connect(fixture.workspace)).id, repository.id);
    assert.equal((await client.sourceLabels()).items[0].id, sourceLabel.id);
    assert.equal((await client.provenance('unstaged', [], job.snapshot_hash)).files.find(file => file.path === 'sample.py')?.source_attribution, 'user_labelled_ai');
    const persisted = await client.job(job.id);
    assert.deepEqual(persisted, job);
    assert.equal((await client.feedback(persisted)).items[0].rating, 'useful');
    assert.equal((await client.jobs({ status: 'completed', scope: 'unstaged', offset: 0 })).total, 1);
    assert.deepEqual((await client.compareReviews(job.id, comparedRun.id)).groups, comparison.groups);
    assert.equal((await client.evidence(job.id, findingId)).finding.id, findingId);
    const restored = await client.refresh();
    assert.ok(restored.unstaged.files.some(file => file.path === 'sample.py'));
    const freshHeaders = await fixture.browserHeaders();
    const browserJob = await jsonRequest(fixture.address, `/api/v1/jobs/${job.id}`, 'GET', freshHeaders);
    assert.deepEqual(browserJob.body, persisted);
    await writeFile(path.join(fixture.workspace, 'sample.py'), source + '# changed\n');
    await assert.rejects(client.evidence(job.id, findingId), error => (error as { code: string }).code === 'SNAPSHOT_CHANGED');
    assert.equal((await client.provenance('unstaged')).files.find(file => file.path === 'sample.py')?.source_attribution, 'unknown');
    await assert.rejects(client.provenance('unstaged', [], job.snapshot_hash), error => (error as { code: string }).code === 'SNAPSHOT_CHANGED');
    await client.deleteSourceLabel(sourceLabel.id);
    assert.equal((await client.sourceLabels()).total, 0);
    assert.equal((await client.deleteJob(job.id)).deleted_jobs, 1);
    await assert.rejects(client.compareReviews(job.id, comparedRun.id), error => (error as { code: string }).code === 'JOB_NOT_FOUND');
    assert.equal((await jsonRequest(fixture.address, `/api/v1/jobs/${job.id}/feedback`, 'GET', freshHeaders)).status, 404);
    assert.equal((await jsonRequest(fixture.address, `/api/v1/repositories/${repository.id}`, 'DELETE', freshHeaders)).status, 204);
    await assert.rejects(client.refresh(), error => (error as { code: string }).code === 'REPOSITORY_NOT_FOUND');
  } finally { client?.dispose(); await fixture.dispose(); }
});
