import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type EvaluationJob } from './api';
import { evaluation as job } from './fixtures/evaluation';
import { EvaluationWorkspace } from './EvaluationWorkspace';

function setup(selected = job) {
  const api = new ApiClient();
  vi.spyOn(api, 'evaluationDatasets').mockResolvedValue({ items: [job.dataset], total: 1, limit: 20, offset: 0 });
  vi.spyOn(api, 'evaluationDataset').mockResolvedValue(job.dataset);
  vi.spyOn(api, 'evaluations').mockResolvedValue({ items: [selected], total: 1, limit: 20, offset: 0 });
  vi.spyOn(api, 'evaluation').mockResolvedValue(selected);
  vi.spyOn(api, 'evaluationEvidence').mockResolvedValue({ dataset_sha256: job.dataset_sha256, case: job.dataset.cases[0], files: [{ path: 'sample.py', before: 'value = 1', after: '<script>alert(1)</script>' }] });
  const onError = vi.fn();
  return { api, onError };
}
async function open() { fireEvent.click(await screen.findByRole('button', { name: /python-review-v1 · local_model/ })); await screen.findByLabelText('Evaluation case detail'); }

describe('evaluation workspace', () => {
  it('ends loading after a failed catalog/history read and allows an explicit reload', async () => {
    const props = setup();
    vi.mocked(props.api.evaluationDatasets).mockRejectedValueOnce(new ApiError('SERVICE_UNAVAILABLE', 'Catalog failed'));
    vi.mocked(props.api.evaluations).mockRejectedValueOnce(new ApiError('SERVICE_UNAVAILABLE', 'History failed'));
    render(<EvaluationWorkspace {...props} />);
    await screen.findByText('Dataset catalog unavailable. Reload evaluations to try again.');
    await screen.findByText('Evaluation history unavailable. Reload evaluations to try again.');
    expect(screen.queryByText('Loading bundled datasets…')).toBeNull();
    expect(screen.queryByText('Loading evaluations…')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Reload evaluations' }));
    await screen.findByText(/Pinned dataset SHA-256/);
    await screen.findByRole('button', { name: /python-review-v1 · local_model/ });
  });

  it('marks a missing selected evaluation unavailable and clears its busy state', async () => {
    const props = setup(); vi.mocked(props.api.evaluation).mockRejectedValue(new ApiError('EVALUATION_NOT_FOUND', 'Evaluation job not found.', 404));
    render(<EvaluationWorkspace {...props} />);
    fireEvent.click(await screen.findByRole('button', { name: /python-review-v1 · local_model/ }));
    await screen.findByText('Selected evaluation unavailable. Reload evaluations to try again.');
    expect(screen.getByLabelText('Evaluation detail').getAttribute('aria-busy')).toBe('false');
    expect(screen.queryByText('Loading selected evaluation…')).toBeNull();
  });

  it('keeps model quality unscored and escapes findings and explicitly loaded source', async () => {
    const props = setup(); const { container } = render(<EvaluationWorkspace {...props} />); await open();
    expect(screen.getAllByText('Not scored').length).toBeGreaterThan(1);
    expect(screen.getByRole('button', { name: 'Save case judgment' }).hasAttribute('disabled')).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Inspect original synthetic source' }));
    await screen.findByLabelText('Synthetic case evidence');
    expect(container.querySelector('img')).toBeNull(); expect(container.querySelector('script')).toBeNull();
    expect(screen.getByLabelText('Synthetic case evidence').textContent).toContain('<script>');
    expect(props.api.evaluationEvidence).toHaveBeenCalledWith(job.id, job.result!.cases[0].id, expect.any(AbortSignal));
  });

  it('reuses a submission key after an ambiguous failure but changes it for changed settings', async () => {
    const props = setup(); vi.spyOn(props.api, 'startEvaluation').mockRejectedValue(new ApiError('SERVICE_UNAVAILABLE', 'Lost submission response'));
    render(<EvaluationWorkspace {...props} />);
    await screen.findByText(/Pinned dataset SHA-256/);
    fireEvent.click(screen.getByRole('button', { name: 'Start deterministic evaluation' })); await screen.findByText(/Lost submission/);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Start deterministic evaluation' }).hasAttribute('disabled')).toBe(false));
    fireEvent.click(screen.getByRole('button', { name: 'Start deterministic evaluation' }));
    await waitFor(() => expect(props.api.startEvaluation).toHaveBeenCalledTimes(2));
    expect(vi.mocked(props.api.startEvaluation).mock.calls[0][1]).toBe(vi.mocked(props.api.startEvaluation).mock.calls[1][1]);
    await screen.findByText(/Lost submission/); fireEvent.change(screen.getByLabelText('Evaluation split', { exact: true }), { target: { value: 'all' } });
    fireEvent.click(screen.getByRole('button', { name: 'Start deterministic evaluation' }));
    await waitFor(() => expect(props.api.startEvaluation).toHaveBeenCalledTimes(3));
    expect(vi.mocked(props.api.startEvaluation).mock.calls[2][1]).not.toBe(vi.mocked(props.api.startEvaluation).mock.calls[0][1]);
  });

  it('sends explicit issue assignments with the original revision and handles conflicts', async () => {
    const props = setup(); vi.spyOn(props.api, 'judgeEvaluation').mockRejectedValue(new ApiError('EVALUATION_JUDGMENT_CONFLICT', 'Reload before judging again', 409));
    render(<EvaluationWorkspace {...props} />); await open();
    fireEvent.click(screen.getByRole('button', { name: 'Inspect original synthetic source' })); await screen.findByLabelText('Synthetic case evidence');
    const finding = job.result!.cases[0].findings[0], issue = job.dataset.cases[0].issues[0];
    fireEvent.change(screen.getByLabelText(`Judgment for ${finding.id}`), { target: { value: `match:${issue.id}` } });
    fireEvent.click(screen.getByRole('button', { name: 'Save case judgment' })); await screen.findByText(/Reload before judging again/);
    expect(props.api.judgeEvaluation).toHaveBeenCalledWith(job.id, job.result!.cases[0].id, { expected_revision: 0, decisions: [{ finding_id: finding.id, verdict: 'match', issue_id: issue.id }] }, expect.any(AbortSignal));
  });

  it('polls, cancels, retries and requires explicit deletion confirmation', async () => {
    const running: EvaluationJob = { ...job, status: 'running', result: null };
    const cancelled: EvaluationJob = { ...job, status: 'cancelled', result: null };
    const props = setup(running);
    vi.spyOn(props.api, 'cancelEvaluation').mockImplementation(async () => { vi.mocked(props.api.evaluation).mockResolvedValue(cancelled); return cancelled; });
    vi.spyOn(props.api, 'retryEvaluation').mockImplementation(async () => { vi.mocked(props.api.evaluation).mockResolvedValue(job); return job; });
    vi.spyOn(props.api, 'deleteEvaluation').mockResolvedValue({ deleted_evaluations: 1, deleted_datasets: 1 });
    render(<EvaluationWorkspace {...props} />);
    fireEvent.click(await screen.findByRole('button', { name: /python-review-v1 · local_model/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel evaluation' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Retry evaluation' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete evaluation' }));
    expect(props.api.deleteEvaluation).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Keep evaluation' }));
    expect(screen.queryByRole('button', { name: 'Confirm evaluation deletion' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Delete evaluation' }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirm evaluation deletion' }));
    await waitFor(() => expect(props.api.deleteEvaluation).toHaveBeenCalledWith(job.id, expect.any(AbortSignal)));
  });

  it('aborts reads and ignores obsolete source after leaving the workspace', async () => {
    const props = setup(); let finish!: (value: Awaited<ReturnType<ApiClient['evaluationEvidence']>>) => void;
    vi.mocked(props.api.evaluationEvidence).mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    const { unmount } = render(<EvaluationWorkspace {...props} />); await open();
    fireEvent.click(screen.getByRole('button', { name: 'Inspect original synthetic source' }));
    const signal = vi.mocked(props.api.evaluationEvidence).mock.calls[0][2]!;
    unmount(); expect(signal.aborted).toBe(true);
    finish({ dataset_sha256: job.dataset_sha256, case: job.dataset.cases[0], files: [] });
    expect(props.onError).not.toHaveBeenCalled();
  });

  it('never enables a model submission without checked explicit options', async () => {
    const props = setup(); render(<EvaluationWorkspace {...props} />);
    await screen.findByText(/Pinned dataset SHA-256/);
    fireEvent.change(screen.getByLabelText('Evaluation provider'), { target: { value: 'local_model' } });
    expect(screen.getByRole('button', { name: 'Start local-model evaluation' }).hasAttribute('disabled')).toBe(true);
    expect(screen.getByRole('button', { name: 'List installed local models' }).hasAttribute('disabled')).toBe(true);
  });
});
