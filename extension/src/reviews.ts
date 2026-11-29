import { ClientError } from './credentials';
import { DiffSnapshot, Finding, JobSummary, ReviewJob } from './apiTypes';

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const hash = /^[0-9a-f]{64}$/;
const record = (value: unknown): value is Record<string, any> => !!value && typeof value === 'object' && !Array.isArray(value);
const count = (value: unknown) => Number.isSafeInteger(value) && Number(value) >= 0;
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === 'string');
export const pending = (job: Pick<JobSummary, 'status'>) => job.status === 'queued' || job.status === 'running';
export const retryable = (job: Pick<JobSummary, 'status'>) => ['failed', 'cancelled', 'interrupted'].includes(job.status);

export function validateJob(value: unknown, repositoryId: string, detail = true): asserts value is ReviewJob {
  function invalid(): never { throw new ClientError('INVALID_API_RESPONSE', 'Review data is invalid or belongs to another registered repository.'); }
  if (!record(value) || !uuid.test(value.id) || value.repository_id !== repositoryId || value.kind !== 'review'
      || !['queued', 'running', 'completed', 'failed', 'cancelled', 'interrupted'].includes(value.status)
      || ![null, 'collecting_context', 'running_checks', 'validating'].includes(value.stage)
      || !['staged', 'unstaged', 'untracked'].includes(value.scope) || !hash.test(value.snapshot_hash)
      || !strings(value.paths) || value.paths.length > 20 || (value.scope !== 'untracked' && value.paths.length)
      || typeof value.cancel_requested !== 'boolean' || typeof value.created_at !== 'string'
      || !(value.retry_of === null || typeof value.retry_of === 'string' && uuid.test(value.retry_of))) invalid();
  if (!detail) return;
  if (value.result === null) { if (value.status === 'completed') invalid(); return; }
  const result = value.result;
  if (!record(result) || value.status !== 'completed' || result.provider !== 'deterministic'
      || typeof result.summary !== 'string' || ![result.files_considered, result.files_analyzed, result.checks_run].every(count)
      || !strings(result.limitations) || !Array.isArray(result.skipped)
      || !result.skipped.every((item: unknown) => record(item) && typeof item.path === 'string' && typeof item.reason === 'string')
      || !Array.isArray(result.findings) || result.findings.length > 100) invalid();
  const ids = new Set();
  for (const finding of result.findings) {
    if (!record(finding) || !uuid.test(finding.id) || ids.has(finding.id) || finding.rule_id !== 'PY001'
        || finding.rule_version !== 1 || finding.severity !== 'warning' || finding.source_attribution !== 'unknown'
        || finding.snapshot_hash !== value.snapshot_hash || finding.side !== 'after' || finding.location_status !== 'validated'
        || ![finding.path, finding.title, finding.description, finding.evidence, finding.suggested_action].every(item => typeof item === 'string')
        || !count(finding.line_start) || finding.line_start < 1 || !count(finding.line_end) || finding.line_end < finding.line_start) invalid();
    ids.add(finding.id);
  }
}

export function findingEvidence(job: ReviewJob, finding: Finding, diff: DiffSnapshot) {
  const file = diff.files.find(item => item.path === finding.path);
  if (job.status !== 'completed' || !job.result?.findings?.some(item => item.id === finding.id)
      || diff.repository_id !== job.repository_id || diff.scope !== job.scope || diff.snapshot_hash !== job.snapshot_hash
      || finding.snapshot_hash !== job.snapshot_hash || !file || file.skip_reason || finding.side !== 'after'
      || finding.location_status !== 'validated' || !finding.path || finding.path.startsWith('/') || finding.path.includes('\0')
      || finding.path.split(/[\\/]/).some(part => part === '..' || part === '.git')
      || !Number.isSafeInteger(finding.line_start) || !Number.isSafeInteger(finding.line_end)
      || finding.line_start < 1 || finding.line_end < finding.line_start || finding.line_end > file.after.split('\n').length
      || !file.added_lines.some(line => line >= finding.line_start && line <= finding.line_end)) {
    throw new ClientError('EVIDENCE_INVALID', 'Finding evidence does not match the reviewed snapshot. Refresh reviews.');
  }
  return file;
}

export function reviewText(job: ReviewJob): string {
  const lines = [`CodeTrace review ${job.id}`, `Repository: ${job.repository_id}`, `Status: ${job.status}${job.cancel_requested ? ' (cancellation requested)' : ''}`,
    `Stage: ${job.stage ?? '—'}`, `Scope: ${job.scope}`, `Snapshot: ${job.snapshot_hash}`, `Created: ${job.created_at}`,
    `Finished: ${job.finished_at ?? '—'}`, `Duration: ${job.started_at && job.finished_at ? `${Math.max(0, (Date.parse(job.finished_at) - Date.parse(job.started_at)) / 1000).toFixed(2)} s` : '—'}`,
    `Retry of: ${job.retry_of ?? '—'}`, ''];
  if (job.error_code) lines.push(`${job.error_code}: ${job.error_message ?? ''}`, '');
  if (job.result) {
    const result = job.result;
    lines.push(`Provider: ${result.provider}`, result.summary,
      `${result.files_analyzed}/${result.files_considered} files analyzed; ${result.checks_run} checks; ${result.findings?.length ?? 0} warnings.`,
      `Stale at completion: ${result.stale_at_completion ?? 'unknown'} (historical; evidence checks again).`, '');
    for (const finding of result.findings ?? []) lines.push(`${finding.rule_id} · ${finding.category} · ${finding.severity} · ${finding.path}:${finding.line_start}-${finding.line_end}`,
      `Finding ID: ${finding.id}`, finding.title, finding.description, finding.evidence, `Suggested action: ${finding.suggested_action}`,
      `Source attribution: ${finding.source_attribution}; ${finding.location_status} after-side location`, '');
    lines.push('Skipped files:', ...result.skipped.map(item => `${item.path}: ${item.reason}`), '', 'Limitations:', ...result.limitations);
  }
  lines.push('', 'Saved inputs only. Warnings are heuristics, not proof of bugs. Source/diff is not stored with the job.',
    'Use CodeTrace: Open Finding Evidence to check the snapshot before navigation.');
  return lines.join('\n');
}
