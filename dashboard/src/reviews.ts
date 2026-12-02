import { ApiError, type Diff, type DiffFile, type Finding, type ReviewJob } from './api';

export const pending = (job: Pick<ReviewJob, 'status'>) => job.status === 'queued' || job.status === 'running';
export const retryable = (job: Pick<ReviewJob, 'status'>) => ['failed', 'cancelled', 'interrupted'].includes(job.status);
export const reviewIdFromHash = () => /^#review=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/i.exec(window.location.hash)?.[1] ?? null;

export type FindingFilters = { severity: string; category: string; rule: string; path: string };
export const emptyFindingFilters: FindingFilters = { severity: '', category: '', rule: '', path: '' };
export function matchesFinding(finding: Finding, filters: FindingFilters) {
  return (!filters.severity || finding.severity === filters.severity)
    && (!filters.category || finding.category === filters.category)
    && (!filters.rule || finding.rule_id === filters.rule)
    && finding.path.toLowerCase().includes(filters.path.trim().toLowerCase());
}

export function evidenceFile(job: ReviewJob, finding: Finding, diff: Diff): DiffFile {
  const file = diff.files.find(file => file.path === finding.path);
  if (job.status !== 'completed' || !job.result?.findings?.some(item => item.id === finding.id)
      || diff.repository_id !== job.repository_id || diff.scope !== job.scope
      || diff.snapshot_hash !== job.snapshot_hash || finding.snapshot_hash !== job.snapshot_hash
      || finding.side !== 'after' || finding.location_status !== 'validated' || !file || file.skip_reason
      || !finding.path || finding.path.startsWith('/') || finding.path.includes('\0')
      || finding.path.split(/[\\/]/).some(part => part === '..' || part === '.git')
      || !Number.isSafeInteger(finding.line_start) || !Number.isSafeInteger(finding.line_end)
      || finding.line_start < 1 || finding.line_end < finding.line_start
      || finding.line_end > file.after.split('\n').length
      || !file.added_lines.some(line => line >= finding.line_start && line <= finding.line_end)) {
    throw new ApiError('EVIDENCE_INVALID', 'Evidence does not match this reviewed snapshot. Refresh the review and try again.');
  }
  return file;
}
