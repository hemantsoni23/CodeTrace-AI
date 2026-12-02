import { ApiError, type ReviewComparison, type ReviewJob } from './api';
import { type FindingFilters, matchesFinding } from './reviews';

export const reviewUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const hash = /^[0-9a-f]{64}$/;

export function validateComparison(value: ReviewComparison, repository: string, baseline: string, candidate: string) {
  const invalid = () => { throw new ApiError('COMPARISON_INVALID', 'Comparison data does not match the selected reviews. Compare again.'); };
  try {
    if (!value || value.candidate_only !== true || value.matching_version !== 'exact_location_title_v1' || baseline === candidate
        || typeof value.computed_at !== 'string' || !Number.isFinite(Date.parse(value.computed_at))
        || value.baseline?.id !== baseline || value.candidate?.id !== candidate
        || ![value.warnings, value.matching_fields, value.input_differences, value.configuration_differences].every(items => Array.isArray(items) && items.every(item => typeof item === 'string'))
        || !Array.isArray(value.groups) || value.groups.length > 200) invalid();
    const seen = [new Set<string>(), new Set<string>()];
    const runs = [value.baseline, value.candidate];
    for (const run of runs) {
      if (run.repository_id !== repository || run.status !== 'completed' || !hash.test(run.snapshot_hash) || !Array.isArray(run.paths)
          || !run.result || !Array.isArray(run.result.findings) || run.result.findings.length > 100) invalid();
      const ids = new Set<string>();
      for (const finding of run.result!.findings ?? []) {
        if (!reviewUuid.test(finding.id) || ids.has(finding.id) || finding.snapshot_hash !== run.snapshot_hash
            || ![finding.path, finding.title, finding.description, finding.evidence, finding.suggested_action].every(item => typeof item === 'string')) invalid();
        ids.add(finding.id);
      }
    }
    const counts = { added: 0, resolved: 0, persisting: 0, ambiguous: 0 };
    const keys = new Set<string>();
    for (const group of value.groups) {
      if (!hash.test(group.match_key) || keys.has(group.match_key) || !Object.hasOwn(counts, group.status)) invalid();
      keys.add(group.match_key); counts[group.status]++;
      const sides = [group.baseline_finding_ids, group.candidate_finding_ids];
      for (const [side, ids] of sides.entries()) {
        if (!Array.isArray(ids) || ids.some(id => seen[side].has(id) || !runs[side].result!.findings?.some(finding => finding.id === id))) invalid();
        for (const id of ids) { if (seen[side].has(id)) invalid(); seen[side].add(id); }
      }
      const [old, next] = sides.map(ids => ids.length);
      const expected = old > 1 || next > 1 ? 'ambiguous' : old && next ? 'persisting' : old ? 'resolved' : 'added';
      if (!old && !next || group.status !== expected) invalid();
    }
    if (runs.some((run, side) => seen[side].size !== run.result!.findings!.length)
        || value.counts.baseline_findings !== seen[0].size || value.counts.candidate_findings !== seen[1].size
        || Object.entries(counts).some(([key, count]) => value.counts[key as keyof typeof counts] !== count)) invalid();
  } catch { invalid(); }
}

export function comparisonGroups(value: ReviewComparison, status: string, filters: FindingFilters) {
  return value.groups.filter(group => (!status || group.status === status)
    && ([value.baseline, value.candidate].some((run, side) => (side ? group.candidate_finding_ids : group.baseline_finding_ids)
      .some(id => run.result!.findings!.some(finding => finding.id === id && matchesFinding(finding, filters))))));
}

export function sameReviewTarget(saved: ReviewJob, current: ReviewJob) {
  return saved.id === current.id && saved.repository_id === current.repository_id && saved.scope === current.scope
    && saved.snapshot_hash === current.snapshot_hash && JSON.stringify([...saved.paths].sort()) === JSON.stringify([...current.paths].sort());
}

export function comparisonMetadata(job: ReviewJob) {
  const { result, ...metadata } = job;
  const { findings: _findings, ...summary } = result!;
  return JSON.stringify({ ...metadata, result: summary }, null, 2);
}
