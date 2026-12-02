import { ClientError } from './credentials';
import { DiffSnapshot, Finding, JobSummary, ReviewJob } from './apiTypes';

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const hash = /^[0-9a-f]{64}$/;
const record = (value: unknown): value is Record<string, any> => !!value && typeof value === 'object' && !Array.isArray(value);
const count = (value: unknown) => Number.isSafeInteger(value) && Number(value) >= 0;
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === 'string');
export const pending = (job: Pick<JobSummary, 'status'>) => job.status === 'queued' || job.status === 'running';
export const retryable = (job: Pick<JobSummary, 'status'>) => ['failed', 'cancelled', 'interrupted'].includes(job.status);

export interface FindingFilters { severity: string; category: string; rule: string; path: string }
export const emptyFindingFilters: FindingFilters = { severity: '', category: '', rule: '', path: '' };
export function normalizeFindingFilters(value: Partial<FindingFilters>): FindingFilters {
  const filters = { ...emptyFindingFilters, ...value };
  if (!['', 'warning', 'info'].includes(filters.severity) || !['', 'correctness', 'security', 'performance', 'maintainability'].includes(filters.category)
      || !['', 'PY001', 'LLM001'].includes(filters.rule) || typeof filters.path !== 'string' || filters.path.length > 256) throw new ClientError('INVALID_FILTER', 'Choose valid finding filters and a path substring of at most 256 characters.');
  return filters;
}
export function matchesFinding(finding: Finding, filters: FindingFilters) {
  return (!filters.severity || finding.severity === filters.severity) && (!filters.category || finding.category === filters.category)
    && (!filters.rule || finding.rule_id === filters.rule) && finding.path.toLowerCase().includes(filters.path.trim().toLowerCase());
}

export function validateJob(value: unknown, repositoryId: string, detail = true): asserts value is ReviewJob {
  function invalid(): never { throw new ClientError('INVALID_API_RESPONSE', 'Review data is invalid or belongs to another registered repository.'); }
  if (!record(value) || !uuid.test(value.id) || value.repository_id !== repositoryId || value.kind !== 'review'
      || !['queued', 'running', 'completed', 'failed', 'cancelled', 'interrupted'].includes(value.status)
      || ![null, 'collecting_context', 'running_checks', 'waiting_for_model', 'validating'].includes(value.stage)
      || !['staged', 'unstaged', 'untracked'].includes(value.scope) || !hash.test(value.snapshot_hash)
      || !strings(value.paths) || value.paths.length > 20 || (value.scope !== 'untracked' && value.paths.length)
      || typeof value.cancel_requested !== 'boolean' || typeof value.created_at !== 'string'
      || !(value.retry_of === null || typeof value.retry_of === 'string' && uuid.test(value.retry_of))) invalid();
  const provider = value.provider ?? 'deterministic';
  if (!['deterministic', 'local_model'].includes(provider) || (provider === 'local_model' && (!record(value.local_model) || typeof value.local_model.model !== 'string'))) invalid();
  if (!detail) return;
  if (value.result === null) { if (value.status === 'completed') invalid(); return; }
  const result = value.result;
  if (!record(result) || value.status !== 'completed' || !['deterministic', 'local_model', 'fixture'].includes(result.provider)
      || typeof result.summary !== 'string' || ![result.files_considered, result.files_analyzed, result.checks_run].every(count)
      || !strings(result.limitations) || !Array.isArray(result.skipped)
      || !result.skipped.every((item: unknown) => record(item) && typeof item.path === 'string' && typeof item.reason === 'string')
      || !Array.isArray(result.findings) || result.findings.length > 100) invalid();
  if (result.provider === 'local_model' && (provider !== 'local_model' || result.model !== value.local_model.model)) invalid();
  if (result.provider === 'deterministic' && provider !== 'deterministic') invalid();
  if (result.provider === 'fixture' && result.model !== 'test-fixture') invalid();
  if (value.context !== undefined && (!record(value.context) || !['diff_only','diff_ast','related'].includes(value.context.mode) || !count(value.context.max_related_files) || value.context.max_related_files < 1 || value.context.max_related_files > 5)) invalid();
  if (result.context_selection != null) {
    const selection = result.context_selection;
    if (!record(selection) || !['diff_only','diff_ast','related'].includes(selection.effective) || selection.requested !== (value.context?.mode ?? 'diff_only') || !count(selection.input_bytes) || selection.input_bytes > 16384
        || !count(selection.related_files) || selection.related_files > 5 || !Array.isArray(selection.items) || selection.items.length > 40 || !strings(selection.limitations)) invalid();
    for (const item of selection.items) {
      if (!record(item) || typeof item.path !== 'string' || item.path.startsWith('/') || item.path.split(/[\\/]/).some((part: string) => part === '..' || part === '.git') || !hash.test(item.content_hash)
          || !['enclosing_definition','imports','related_candidate'].includes(item.role) || !['staged','unstaged','untracked','saved_worktree'].includes(item.source_scope)
          || !count(item.line_start) || item.line_start < 1 || !count(item.line_end) || item.line_end < item.line_start || !strings(item.reasons) || typeof item.truncated !== 'boolean') invalid();
    }
    if (selection.items.filter((item: Record<string, unknown>) => item.role === 'related_candidate').length !== selection.related_files) invalid();
  }
  const ids = new Set();
  for (const finding of result.findings) {
    if (!record(finding) || !uuid.test(finding.id) || ids.has(finding.id) || !['PY001','LLM001'].includes(finding.rule_id)
        || finding.rule_id !== (result.provider === 'deterministic' ? 'PY001' : 'LLM001')
        || !['correctness', 'security', 'performance', 'maintainability'].includes(finding.category) || finding.rule_version !== 1 || !['warning','info'].includes(finding.severity) || finding.source_attribution !== 'unknown'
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

export function reviewText(job: ReviewJob, filters: FindingFilters = emptyFindingFilters): string {
  const lines = [`CodeTrace review ${job.id}`, `Repository: ${job.repository_id}`, `Status: ${job.status}${job.cancel_requested ? ' (cancellation requested)' : ''}`,
    `Stage: ${job.stage ?? '—'}`, `Scope: ${job.scope}`, `Snapshot: ${job.snapshot_hash}`, `Created: ${job.created_at}`,
    `Finished: ${job.finished_at ?? '—'}`, `Duration: ${job.started_at && job.finished_at ? `${Math.max(0, (Date.parse(job.finished_at) - Date.parse(job.started_at)) / 1000).toFixed(2)} s` : '—'}`,
    `Retry of: ${job.retry_of ?? '—'}`, ''];
  if (job.error_code) lines.push(`${job.error_code}: ${job.error_message ?? ''}`, '');
  if (job.result) {
    const result = job.result;
    lines.push(`Provider: ${result.provider}`, `Model: ${result.model ?? 'none'}; runtime: ${result.runtime_version ?? 'none'}; digest: ${result.model_digest ?? 'none'}`,
      `Context: ${result.context_scope ?? 'deterministic_ast'}; ${result.context_bytes ?? 0} bytes; attempts: ${result.attempts ?? 0}; latency: ${result.latency_ms ?? 0} ms`,
      `Runtime-reported prompt/output tokens: ${result.prompt_tokens ?? 'unavailable'} / ${result.completion_tokens ?? 'unavailable'}`, result.summary,
      `${result.files_analyzed}/${result.files_considered} files analyzed; ${result.checks_run} checks; ${result.findings?.length ?? 0} findings.`,
      `Stale at completion: ${result.stale_at_completion ?? 'unknown'} (historical; evidence checks again).`, '');
    if (result.context_selection) {
      const selection = result.context_selection;
      lines.push(`Context selection: requested ${selection.requested}; effective ${selection.effective}; ${selection.input_bytes} bytes; ${selection.related_files} related files.`,
        `Related source stale at completion: ${result.context_stale_at_completion ?? 'unknown'} (historical).`,
        ...(selection.items ?? []).map(item => `${item.path}:${item.line_start}-${item.line_end} · ${item.role} · ${item.source_scope}${item.truncated ? ' · truncated' : ''}\nHash ${item.content_hash}\n${item.reasons.join(' ')}`),
        ...(selection.skipped ?? []).map(item => `Omitted: ${item.path}: ${item.reason}`), '');
    }
    const visible = (result.findings ?? []).filter(finding => matchesFinding(finding, filters));
    lines.push(`Showing ${visible.length} of ${result.findings?.length ?? 0} retained findings. View filters: ${JSON.stringify(filters)}. Full totals above are unchanged.`, '');
    for (const finding of visible) lines.push(`${finding.rule_id} · ${finding.category} · ${finding.severity} · ${finding.path}:${finding.line_start}-${finding.line_end}`,
      `Finding ID: ${finding.id}`, finding.title, finding.description, finding.evidence, `Suggested action: ${finding.suggested_action}`,
      `Source attribution: ${finding.source_attribution}; ${finding.location_status} after-side location`, '');
    lines.push('Skipped files:', ...result.skipped.map(item => `${item.path}: ${item.reason}`), '', 'Limitations:', ...result.limitations);
  }
  lines.push('', 'Saved inputs only. Warnings are heuristics, not proof of bugs. Source/diff is not stored with the job.',
    'Use CodeTrace: Open Finding Evidence to check the snapshot before navigation.');
  return lines.join('\n');
}
