import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type Diff, type Finding, type Repository, type ReviewJob } from './api';
import { ReviewWorkspace } from './ReviewWorkspace';
import { evidenceFile } from './reviews';

const id = '11111111-1111-4111-8111-111111111111';
const hash = 'a'.repeat(64);
const repository: Repository = { id, name: 'Demo', root: '/tmp/demo', exclusions: [], limits: { max_files: 20, max_file_bytes: 524288, max_context_bytes: 204800 }, is_active: true, created_at: '', updated_at: '' };
const finding: Finding = { id: '22222222-2222-4222-8222-222222222222', fingerprint: hash, rule_id: 'PY001', rule_version: 1, category: 'correctness', severity: 'warning', title: '<img src=x onerror=alert(1)>', description: 'Description', path: 'sample.py', side: 'after', line_start: 3, line_end: 4, snapshot_hash: hash, location_status: 'validated', evidence: 'New bare handler', suggested_action: 'Handle the expected exception', source_attribution: 'unknown' };
const job: ReviewJob = { provider: 'deterministic', local_model: null, id: '33333333-3333-4333-8333-333333333333', repository_id: id, kind: 'review', status: 'completed', stage: null, scope: 'unstaged', paths: [], snapshot_hash: hash, base_ref: null, limits: repository.limits, exclusions: [], retry_of: null, cancel_requested: false, created_at: '2026-11-29T00:00:00Z', started_at: null, finished_at: '2026-11-29T00:00:01Z', error_code: null, error_message: null, result: { provider: 'deterministic', context_scope: 'deterministic_ast', context_bytes: 0, attempts: 0, latency_ms: 0, summary: '1 warning', files_considered: 1, files_analyzed: 1, checks_run: 1, skipped: [], limitations: ['Heuristic only'], stale_at_completion: false, findings: [finding] } };
const diff: Diff = { repository_id: id, scope: 'unstaged', snapshot_hash: hash, base_ref: null, captured_at: '', limits: repository.limits, limitations: [], untracked: [], files: [{ path: 'sample.py', old_path: null, status: 'modified', before: '', after: 'try:\n    work()\nexcept:\n    pass\n', diff: '', hunks: [{ old_start: 0, old_count: 0, new_start: 1, new_count: 4 }], added_lines: [1, 2, 3, 4], removed_lines: [], additions: 4, deletions: 0, target_hash: hash, skip_reason: null }] };

function setup(selected: ReviewJob = job) {
  const api = new ApiClient();
  vi.spyOn(api, 'jobs').mockResolvedValue({ items: [selected], total: 1, offset: 0, limit: 20 });
  vi.spyOn(api, 'job').mockResolvedValue(selected);
  vi.spyOn(api, 'feedback').mockResolvedValue({ job_id: selected.id, items: [] });
  vi.spyOn(api, 'retention').mockResolvedValue({ max_age_days: null, max_terminal_jobs: null });
  vi.spyOn(api, 'reviewEvidence').mockResolvedValue(diff);
  const props = { api, repository, draft: null, jobId: selected.id, onOpenJob: vi.fn(), onError: vi.fn() };
  return { api, props };
}

describe('review workflow', () => {
  it('renders static finding text and opens validated source with highlighted lines', async () => {
    const { api, props } = setup();
    const { container } = render(<ReviewWorkspace {...props} />);
    fireEvent.click(await screen.findByRole('button', { name: /Open evidence/ }));
    expect(await screen.findByLabelText('Validated finding evidence')).toBeTruthy();
    expect(container.querySelector('img')).toBeNull();
    expect(container.querySelectorAll('.evidence-line')).toHaveLength(2);
    expect(api.reviewEvidence).toHaveBeenCalledWith(job, expect.any(AbortSignal));
    expect(screen.getByText(/Finding ID/).textContent).toContain(finding.id);
  });

  it('removes previously opened source when a later evidence check is stale', async () => {
    const { api, props } = setup(); render(<ReviewWorkspace {...props} />);
    fireEvent.click(await screen.findByRole('button', { name: /Open evidence/ }));
    await screen.findByLabelText('Validated finding evidence');
    vi.mocked(api.reviewEvidence).mockRejectedValue(new ApiError('SNAPSHOT_CHANGED', 'Changed', 409));
    fireEvent.click(screen.getByRole('button', { name: /Open evidence/ }));
    expect(await screen.findByText(/Evidence is stale/)).toBeTruthy();
    expect(screen.queryByLabelText('Validated finding evidence')).toBeNull();
    expect(screen.getByText(finding.title)).toBeTruthy();
  });

  it('polls pending jobs to completion and aborts outstanding reads on unmount', async () => {
    vi.useFakeTimers();
    const { api, props } = setup({ ...job, status: 'running', stage: 'running_checks', result: null });
    vi.mocked(api.job).mockResolvedValueOnce({ ...job, status: 'running', stage: 'running_checks', result: null }).mockResolvedValue(job);
    const { unmount } = render(<ReviewWorkspace {...props} />);
    try {
      await act(async () => {});
      expect(screen.getAllByText('running_checks').length).toBeGreaterThan(0);
      expect(api.job).toHaveBeenCalledTimes(1);
      await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
      expect(screen.getByRole('button', { name: /Open evidence/ })).toBeTruthy();
      expect(api.job).toHaveBeenCalledTimes(2);
      const signal = vi.mocked(api.job).mock.calls[0][1]!;
      unmount(); expect(signal.aborted).toBe(true);
    } finally { unmount(); vi.useRealTimers(); }
  });

  it('reuses the idempotency key after an ambiguous submission failure', async () => {
    const { api, props } = setup();
    vi.spyOn(api, 'startReview').mockRejectedValueOnce(new ApiError('SERVICE_UNAVAILABLE', 'Lost response')).mockResolvedValue(job);
    render(<ReviewWorkspace {...props} jobId={null} />);
    fireEvent.click(screen.getByRole('button', { name: 'Start deterministic review' }));
    await screen.findByText(/Lost response/);
    fireEvent.click(screen.getByRole('button', { name: 'Start deterministic review' }));
    await waitFor(() => expect(props.onOpenJob).toHaveBeenCalledWith(job.id));
    const calls = vi.mocked(api.startReview).mock.calls;
    expect(calls[0][1]).toBe(calls[1][1]);
    expect(calls[0][0]).toEqual({ provider: 'deterministic', repository_id: id, scope: 'unstaged', paths: [], snapshot_hash: null });
  });

  it('cancels a pending job and retries as a different persisted run', async () => {
    const cancelled: ReviewJob = { ...job, status: 'cancelled', result: null };
    const { api, props } = setup({ ...job, status: 'queued', result: null });
    let completeCancellation!: (value: ReviewJob) => void;
    vi.spyOn(api, 'cancelReview').mockImplementation(() => new Promise(resolve => { completeCancellation = resolve; }));
    vi.spyOn(api, 'retryReview').mockResolvedValue({ ...job, id, retry_of: job.id });
    render(<ReviewWorkspace {...props} />);
    const detail = within(screen.getByRole('region', { name: 'Review detail' }));
    fireEvent.click(await detail.findByRole('button', { name: 'Cancel review' }));
    expect(api.cancelReview).toHaveBeenCalledWith(job.id, expect.any(AbortSignal));
    expect(detail.queryByRole('button', { name: 'Retry with current saved inputs' })).toBeNull();
    await act(async () => {
      vi.mocked(api.job).mockResolvedValue(cancelled);
      completeCancellation(cancelled);
    });
    await act(async () => { fireEvent.click(detail.getByRole('button', { name: 'Retry with current saved inputs' })); });
    expect(props.onOpenJob).toHaveBeenCalledWith(id);
    expect(api.retryReview).toHaveBeenCalledWith(job.id, expect.any(String), expect.any(AbortSignal));
  });

  it('stops on session expiry and rejects a job from another repository', async () => {
    const { api, props } = setup();
    vi.mocked(api.job).mockRejectedValue(new ApiError('UNAUTHENTICATED', 'Session ended', 401));
    const { unmount } = render(<ReviewWorkspace {...props} />);
    await screen.findByText(/Session ended/);
    expect(props.onError).toHaveBeenCalledWith(expect.objectContaining({ status: 401 }));
    unmount(); vi.mocked(api.job).mockResolvedValue({ ...job, repository_id: 'other' });
    render(<ReviewWorkspace {...props} />);
    await screen.findByText(/belongs to another repository/);
    expect(screen.queryByText(finding.title)).toBeNull();
  });

  it('keeps no-checks and skipped results explicit', async () => {
    const { props } = setup({ ...job, result: { ...job.result!, findings: [], checks_run: 0, summary: 'No checks ran.', skipped: [{ path: 'broken.py', reason: 'Parse failed' }] } });
    render(<ReviewWorkspace {...props} />);
    expect(await screen.findByText('No checks ran.')).toBeTruthy();
    expect(screen.getByText(/0 checks/)).toBeTruthy();
    expect(screen.getByText(/Parse failed/)).toBeTruthy();
  });
});

it('rejects mismatched scope/hash, unvalidated/out-of-range/non-added evidence and traversal', () => {
  for (const candidate of [{ ...diff, scope: 'staged' as const }, { ...diff, snapshot_hash: 'b'.repeat(64) }, { ...diff, repository_id: 'other' }]) expect(() => evidenceFile(job, finding, candidate)).toThrow(/does not match/);
  for (const candidate of [{ ...finding, line_end: 99 }, { ...finding, path: '../sample.py' }, { ...finding, line_start: 5, line_end: 5 }]) expect(() => evidenceFile(job, candidate, diff)).toThrow();
});


it('loads and persists explicit feedback without changing review content', async () => {
  const { api, props } = setup();
  vi.spyOn(api, 'setFeedback').mockResolvedValue({ finding_id: finding.id, rating: 'useful', updated_at: '2026-11-29T00:00:00Z' });
  render(<ReviewWorkspace {...props} />);
  const select = await screen.findByLabelText('Feedback for sample.py:3');
  await waitFor(() => expect((select as HTMLSelectElement).disabled).toBe(false));
  fireEvent.change(select, { target: { value: 'useful' } });
  await screen.findByText(/Feedback is a usefulness signal/);
  expect(api.setFeedback).toHaveBeenCalledWith(job.id, finding.id, 'useful', expect.any(AbortSignal));
  expect(screen.getByText(finding.title)).toBeTruthy();
});

it('requests explicit history filters and next/previous pages', async () => {
  const { api, props } = setup();
  vi.mocked(api.jobs).mockResolvedValue({ items: [job], total: 21, offset: 0, limit: 20 });
  render(<ReviewWorkspace {...props} />);
  await waitFor(() => expect((screen.getByRole('button', { name: 'Apply history filters' }) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.change(screen.getByLabelText('History status'), { target: { value: 'completed' } });
  fireEvent.change(screen.getByLabelText('History scope'), { target: { value: 'unstaged' } });
  fireEvent.click(screen.getByRole('button', { name: 'Apply history filters' }));
  await waitFor(() => expect(api.jobs).toHaveBeenCalledWith(id, expect.any(AbortSignal), expect.objectContaining({ status: 'completed', scope: 'unstaged', offset: 0 })));
  await waitFor(() => expect((screen.getByRole('button', { name: 'Next reviews' }) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(screen.getByRole('button', { name: 'Next reviews' }));
  await waitFor(() => expect(api.jobs).toHaveBeenCalledWith(id, expect.any(AbortSignal), expect.objectContaining({ offset: 20 })));
});


it('shows local-model metadata and escapes model suggestion text', async () => {
  const { props } = setup({ ...job, provider: 'local_model', local_model: { model: 'fixture-code:1', runtime_url: 'http://127.0.0.1:11434', local_only: true, timeout_seconds: 90, max_context_bytes: 8192 }, result: { ...job.result!, provider: 'local_model', model: 'fixture-code:1', runtime_version: 'fixture-runtime', context_scope: 'changed_lines', context_bytes: 1024, attempts: 1, latency_ms: 100, findings: [{ ...finding, rule_id: 'LLM001', severity: 'info' }] } });
  const { container } = render(<ReviewWorkspace {...props} />);
  await screen.findByText(/Model: fixture-code:1/);
  expect(screen.getByText(/Runtime-reported prompt\/output tokens/).textContent).toContain('unavailable');
  expect(container.querySelector('img')).toBeNull();
});

it('filters retained findings locally, preserves totals and clears checked source on filter changes', async () => {
  const { api, props } = setup(); render(<ReviewWorkspace {...props} />);
  fireEvent.click(await screen.findByRole('button', { name: /Open evidence/ }));
  await screen.findByLabelText('Validated finding evidence');
  fireEvent.change(screen.getByLabelText('Finding category'), { target: { value: 'security' } });
  expect(screen.getByText('No findings match these filters.')).toBeTruthy();
  expect(screen.getByText(/Showing 0 of 1 retained findings/)).toBeTruthy();
  expect(screen.queryByLabelText('Validated finding evidence')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Clear finding filters' }));
  expect(screen.getByText(finding.title)).toBeTruthy();
  expect(api.reviewEvidence).toHaveBeenCalledTimes(1);
  expect(job.result!.findings).toHaveLength(1);
});
