import { ReviewComparison, ReviewJob } from './apiTypes';
import { ClientError } from './credentials';
import { emptyFindingFilters, FindingFilters, matchesFinding, validateJob } from './reviews';

const hash = /^[0-9a-f]{64}$/;
const object = (value: unknown): value is Record<string, any> => !!value && typeof value === 'object' && !Array.isArray(value);
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === 'string');

export function validateComparison(value: unknown, repositoryId: string, baseline: string, candidate: string): asserts value is ReviewComparison {
  function invalid(): never { throw new ClientError('INVALID_API_RESPONSE', 'Comparison data does not match the selected saved reviews.'); }
  if (!object(value) || value.candidate_only !== true || value.matching_version !== 'exact_location_title_v1' || baseline === candidate
      || typeof value.computed_at !== 'string' || !Number.isFinite(Date.parse(value.computed_at))
      || ![value.matching_fields, value.warnings, value.input_differences, value.configuration_differences].every(strings)
      || !object(value.counts) || !Array.isArray(value.groups) || value.groups.length > 200) invalid();
  validateJob(value.baseline, repositoryId); validateJob(value.candidate, repositoryId);
  if (value.baseline.id !== baseline || value.candidate.id !== candidate || value.baseline.status !== 'completed' || value.candidate.status !== 'completed') invalid();
  const runs = [value.baseline, value.candidate], seen = [new Set<string>(), new Set<string>()], keys = new Set<string>();
  const counts = { added: 0, resolved: 0, persisting: 0, ambiguous: 0 };
  for (const group of value.groups) {
    if (!object(group) || !hash.test(group.match_key) || keys.has(group.match_key) || !Object.hasOwn(counts, group.status)) invalid();
    keys.add(group.match_key); counts[group.status as keyof typeof counts]++;
    const sides = [group.baseline_finding_ids, group.candidate_finding_ids];
    for (const [side, ids] of sides.entries()) {
      if (!strings(ids) || ids.some(id => seen[side].has(id) || !runs[side].result!.findings?.some(finding => finding.id === id))) invalid();
      for (const id of ids) { if (seen[side].has(id)) invalid(); seen[side].add(id); }
    }
    const [old, next] = sides.map(ids => ids.length);
    const expected = old > 1 || next > 1 ? 'ambiguous' : old && next ? 'persisting' : old ? 'resolved' : 'added';
    if (!old && !next || group.status !== expected) invalid();
  }
  if (runs.some((run, side) => seen[side].size !== run.result!.findings!.length)
      || value.counts.baseline_findings !== seen[0].size || value.counts.candidate_findings !== seen[1].size
      || Object.entries(counts).some(([key, count]) => value.counts[key] !== count)) invalid();
}

export function visibleComparisonGroups(value: ReviewComparison, filters: FindingFilters, status = '') {
  return value.groups.filter(group => (!status || group.status === status) && [value.baseline, value.candidate].some((run, side) =>
    (side ? group.candidate_finding_ids : group.baseline_finding_ids).some(id => run.result!.findings!.some(finding => finding.id === id && matchesFinding(finding, filters)))));
}

export function sameReviewTarget(saved: ReviewJob, current: ReviewJob) {
  return saved.id === current.id && saved.repository_id === current.repository_id && saved.scope === current.scope
    && saved.snapshot_hash === current.snapshot_hash && JSON.stringify([...saved.paths].sort()) === JSON.stringify([...current.paths].sort());
}

export function comparisonText(value: ReviewComparison, filters: FindingFilters = emptyFindingFilters, status = '') {
  const groups = visibleComparisonGroups(value, filters, status);
  const lines = ['CodeTrace saved review comparison', 'Candidate findings only. Added/resolved do not verify bug introduction or fixes.',
    `Calculated: ${value.computed_at}; policy: ${value.matching_version}`, `Matching fields: ${value.matching_fields.join(', ')}`,
    `Full groups: ${value.counts.added} added; ${value.counts.resolved} resolved; ${value.counts.persisting} persisting; ${value.counts.ambiguous} ambiguous`,
    `Original findings: ${value.counts.baseline_findings} baseline; ${value.counts.candidate_findings} candidate`,
    `Saved input differences: ${value.input_differences.join(', ') || 'none'}`, `Reviewer/context differences: ${value.configuration_differences.join(', ') || 'none'}`,
    `Showing ${groups.length}/${value.groups.length} groups. Filters: ${JSON.stringify(filters)}; group: ${status || 'all'}. A matching member keeps the whole group visible. Full counts are unchanged.`, '', ...value.warnings, ''];
  for (const [side, job] of [['Baseline', value.baseline], ['Candidate', value.candidate]] as const) {
    const { result, ...metadata } = job;
    const { findings: _findings, ...summary } = result!;
    lines.push(`${side} original configuration and coverage:`, JSON.stringify({ ...metadata, result: summary }, null, 2), '');
  }
  for (const group of groups) {
    lines.push(`${group.status} candidates; key ${group.match_key}`);
    for (const [side, job, ids] of [['Baseline', value.baseline, group.baseline_finding_ids], ['Candidate', value.candidate, group.candidate_finding_ids]] as const) {
      lines.push(`${side}: ${job.id} (${job.scope}; ${job.snapshot_hash})`);
      for (const id of ids) {
        const finding = job.result!.findings!.find(item => item.id === id)!;
        lines.push(`${finding.id}: ${finding.rule_id} · ${finding.category} · ${finding.severity} · ${finding.path}:${finding.line_start}-${finding.line_end}`,
          finding.title, finding.description, `Source: ${finding.source_attribution}`);
      }
      if (!ids.length) lines.push('No matching candidate on this side.');
    }
    lines.push('');
  }
  lines.push('Use CodeTrace: Open Comparison Finding Evidence to recheck the original retained run and saved inputs. No source is opened by this report.');
  return lines.join('\n');
}
