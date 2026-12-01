import assert from 'node:assert/strict';
import test from 'node:test';
import { ProvenanceReport, SourceLabel } from '../src/apiTypes';
import { provenanceText, sameLabelTarget, validateProvenance, validateSourceLabel } from '../src/provenance';

const id = '11111111-1111-4111-8111-111111111111', hash = 'a'.repeat(64);
const label: SourceLabel = { id: '22222222-2222-4222-8222-222222222222', repository_id: id, scope: 'unstaged', paths: [], snapshot_hash: hash, path: 'sample.py', label: 'user_labelled_ai', range: null, content_hash: 'b'.repeat(64), created_at: '2026-12-01T00:00:00Z', source: 'user_action' };
const report: ProvenanceReport = { repository_id: id, scope: 'unstaged', paths: [], snapshot_hash: hash, captured_at: label.created_at, freshness: 'matched_at_capture', adapter_state: 'unavailable', limitations: [], files: [{ path: 'sample.py', content_hash: label.content_hash, source_attribution: 'user_labelled_ai', status: 'user_labelled', labelable: true, ranges: [{ start: 1, end: 2, source_attribution: 'user_labelled_ai', status: 'user_labelled', label_ids: [label.id] }], labels: [label], events: [], limitations: [] }] };

test('provenance reader binds label references, repository, scope, paths, hash and self-report kind', () => {
  validateProvenance(report, id, 'unstaged', [], hash);
  for (const mutate of [
    (value: any) => { value.repository_id = label.id; },
    (value: any) => { value.snapshot_hash = 'c'.repeat(64); },
    (value: any) => { value.scope = 'staged'; },
    (value: any) => { value.files[0].path = '../outside.py'; },
    (value: any) => { value.files[0].source_attribution = 'recorded_ai'; },
    (value: any) => { value.files[0].labels[0].snapshot_hash = 'd'.repeat(64); },
    (value: any) => { value.files[0].ranges[0].label_ids = [id]; },
    (value: any) => { value.files[0].labels = []; },
  ]) { const value = structuredClone(report); mutate(value); assert.throws(() => validateProvenance(value, id, 'unstaged', [], hash), /Source evidence/); }
});

test('source label targets and metadata documents never infer model from agent or review identity', () => {
  validateSourceLabel(label, id);
  assert.equal(sameLabelTarget(label, { scope: 'unstaged', snapshot_hash: hash, path: 'sample.py', label: 'user_labelled_ai' }), true);
  assert.equal(sameLabelTarget(label, { scope: 'unstaged', snapshot_hash: hash, path: 'sample.py', label: 'user_labelled_human' }), false);
  const text = provenanceText(report); assert.ok(text.includes(label.id)); assert.ok(text.includes('self-reports'));
  assert.ok(text.includes('Agent adapter: unavailable')); assert.ok(!text.includes('qwen'));
});
