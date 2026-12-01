import assert from 'node:assert/strict';
import test from 'node:test';
import { DiffSnapshot, Finding } from '../src/apiTypes';
import { findingEvidence, validateJob, reviewText } from '../src/reviews';

import { reviewJob } from './reviewFixture';
const finding = reviewJob.result!.findings![0];
const diff = { repository_id: reviewJob.repository_id, scope: reviewJob.scope, snapshot_hash: reviewJob.snapshot_hash, files: [{ path: 'sample.py', after: 'try:\n    work()\nexcept:\n    pass\n', added_lines: [1, 2, 3, 4], skip_reason: null }] } as DiffSnapshot;

test('review data rejects foreign repositories, mismatched hashes, duplicate findings and invalid lifecycle data', () => {
  validateJob(reviewJob, reviewJob.repository_id);
  for (const candidate of [{ ...reviewJob, repository_id: 'other' }, { ...reviewJob, status: 'unknown' }, { ...reviewJob, result: null },
    { ...reviewJob, result: { ...reviewJob.result, findings: [finding, finding] } },
    { ...reviewJob, result: { ...reviewJob.result, findings: [{ ...finding, snapshot_hash: 'b'.repeat(64) }] } }]) assert.throws(() => validateJob(candidate, reviewJob.repository_id));
  assert.match(reviewText(reviewJob), new RegExp(finding.id));
  assert.match(reviewText(reviewJob), /Source attribution: unknown/);
});

test('finding navigation checks membership, scope, fingerprint, added lines, ranges and relative paths', () => {
  assert.equal(findingEvidence(reviewJob, finding, diff).path, finding.path);
  for (const candidate of [{ ...diff, snapshot_hash: 'c'.repeat(64) }, { ...diff, scope: 'staged' as const }, { ...diff, repository_id: 'other' }]) assert.throws(() => findingEvidence(reviewJob, finding, candidate));
  for (const candidate of [{ ...finding, id: 'other' }, { ...finding, path: '../sample.py' }, { ...finding, line_end: 999 }, { ...finding, line_start: 5, line_end: 5 }]) assert.throws(() => findingEvidence(reviewJob, candidate as Finding, diff));
});


test('local model findings retain explicit provider/model identity and validated navigation', () => {
  const job = { ...reviewJob, provider: 'local_model' as const, local_model: { model: 'fixture-code:1', runtime_url: 'http://127.0.0.1:11434', local_only: true as const, timeout_seconds: 90, max_context_bytes: 8192 }, result: { ...reviewJob.result!, provider: 'local_model' as const, model: 'fixture-code:1', context_scope: 'changed_lines' as const, findings: [{ ...finding, rule_id: 'LLM001' as const, category: 'security' as const, severity: 'info' as const }] } };
  validateJob(job, job.repository_id);
  assert.equal(findingEvidence(job, job.result.findings[0], diff).path, finding.path);
  assert.match(reviewText(job), /Model: fixture-code:1/);
  assert.throws(() => validateJob({ ...job, result: { ...job.result, model: 'another-model' } }, job.repository_id));
});

test('context metadata remains separate from finding evidence and is rendered without retained source', () => {
  const model = { model: 'fixture-code:1', runtime_url: 'http://127.0.0.1:11434', local_only: true as const, timeout_seconds: 90, max_context_bytes: 8192 };
  const selection = { requested: 'related' as const, effective: 'related' as const, input_bytes: 1024, related_files: 1, generation_id: reviewJob.id, items: [{ path: 'helpers.py', content_hash: 'c'.repeat(64), source_scope: 'saved_worktree' as const, role: 'related_candidate' as const, line_start: 1, line_end: 2, reasons: ['Identifier overlap'], truncated: false, generation_id: reviewJob.id }], skipped: [], limitations: ['Candidates are unresolved.'] };
  const job = { ...reviewJob, provider: 'local_model' as const, local_model: model, context: { mode: 'related' as const, max_related_files: 3 }, result: { ...reviewJob.result!, provider: 'local_model' as const, model: model.model, context_selection: selection, context_stale_at_completion: false, findings: [{ ...finding, rule_id: 'LLM001' as const }] } };
  validateJob(job, job.repository_id);
  assert.match(reviewText(job), /requested related; effective related/);
  assert.match(reviewText(job), /helpers.py:1-2/);
  assert.throws(() => validateJob({ ...job, result: { ...job.result, context_selection: { ...selection, input_bytes: 999999 } } }, job.repository_id));
  assert.throws(() => findingEvidence(job, { ...finding, path: 'helpers.py' }, diff));
});
