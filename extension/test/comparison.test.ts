import assert from 'node:assert/strict';
import test from 'node:test';
import { comparisonText, validateComparison, visibleComparisonGroups } from '../src/comparison';
import { emptyFindingFilters, normalizeFindingFilters, reviewText } from '../src/reviews';
import { comparisonFixture as value } from './comparisonFixture';

test('comparison reader validates roles, result ownership, counts and complete nonduplicated references', () => {
  validateComparison(value, value.baseline.repository_id, value.baseline.id, value.candidate.id);
  for (const candidate of [
    { ...value, candidate_only: false }, { ...value, matching_version: 'semantic' }, { ...value, baseline: value.candidate },
    { ...value, candidate: { ...value.candidate, repository_id: 'foreign' } },
    { ...value, counts: { ...value.counts, persisting: 3 } }, { ...value, groups: [] },
    { ...value, groups: [{ ...value.groups[0], baseline_finding_ids: [value.baseline.result!.findings![0].id, value.baseline.result!.findings![0].id] }] },
    { ...value, groups: [{ ...value.groups[0], candidate_finding_ids: [value.baseline.result!.findings![0].id] }] },
  ]) assert.throws(() => validateComparison(candidate, value.baseline.repository_id, value.baseline.id, value.candidate.id));
});

test('comparison filters affect whole-group display while full counts and original metadata stay visible', () => {
  const filters = normalizeFindingFilters({ severity: 'info' });
  assert.equal(visibleComparisonGroups(value, filters).length, 0);
  const text = comparisonText(value, filters);
  assert.match(text, /Full groups: 0 added; 0 resolved; 1 persisting/);
  assert.match(text, /Showing 0\/1 groups/);
  assert.match(text, new RegExp(value.baseline.snapshot_hash));
  assert.match(text, /No source is opened/);
  assert.equal(visibleComparisonGroups(value, emptyFindingFilters, 'added').length, 0);
  assert.equal(visibleComparisonGroups(value, normalizeFindingFilters({ path: 'SAMPLE.PY' })).length, 1);
});

test('finding filters preserve saved totals, reject malformed inputs and do not change the review', () => {
  const original = structuredClone(value.baseline);
  const text = reviewText(value.baseline, normalizeFindingFilters({ category: 'security' }));
  assert.match(text, /Showing 0 of 1 retained findings/);
  assert.doesNotMatch(text, /Finding ID:/);
  assert.deepEqual(value.baseline, original);
  for (const filters of [{ category: 'all' }, { severity: 'critical' }, { rule: 'unknown' }, { path: 'x'.repeat(257) }]) assert.throws(() => normalizeFindingFilters(filters));
});
