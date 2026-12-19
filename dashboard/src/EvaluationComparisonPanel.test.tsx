import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type EvaluationComparison } from './api';
import { EvaluationComparisonPanel, validateEvaluationComparison } from './EvaluationComparisonPanel';
import { baselineId, candidateId, evaluationComparison } from './fixtures/evaluationComparison';
import { evaluation as job } from './fixtures/evaluation';

function setup() {
  const api = new ApiClient(); vi.spyOn(api, 'compareEvaluations').mockResolvedValue(evaluationComparison());
  return { api, selected: job, revision: 0, disabled: false, onOpen: vi.fn(), onError: vi.fn() };
}
function pins() {
  fireEvent.change(screen.getByLabelText('Baseline evaluation ID'), { target: { value: baselineId } });
  fireEvent.change(screen.getByLabelText('Candidate evaluation ID'), { target: { value: candidateId } });
}

describe('evaluation comparison', () => {
  it('pins the selected evaluation, keeps pending quality explicit and escapes case labels', async () => {
    const props = setup(); const { container } = render(<EvaluationComparisonPanel {...props} />);
    fireEvent.click(screen.getByRole('button', { name: 'Use selected evaluation as baseline' }));
    expect((screen.getByLabelText('Baseline evaluation ID') as HTMLInputElement).value).toBe(job.id);
    fireEvent.change(screen.getByLabelText('Candidate evaluation ID'), { target: { value: candidateId } });
    fireEvent.click(screen.getByRole('button', { name: 'Compare evaluation reports' }));
    const report = await screen.findByLabelText('Evaluation comparison report');
    expect(report.textContent).toContain('Quality deltas unavailable');
    expect(within(report).getByLabelText('Quality comparison').textContent).toContain('Unavailable');
    expect(container.querySelector('img')).toBeNull();
    expect(report.textContent).toContain('<img src=x onerror=alert(1)>');
    fireEvent.click(screen.getByRole('button', { name: 'Open candidate evaluation' }));
    expect(props.onOpen).toHaveBeenCalledWith(candidateId);
    fireEvent.change(screen.getByLabelText('Comparison case filter'), { target: { value: 'clean' } });
    expect(screen.getByText('Showing 0 of 1 cases. Full metrics above do not change with this view filter.')).toBeTruthy();
    expect(within(report).getByLabelText('Execution and coverage comparison')).toBeTruthy();
  });

  it('invalidates the report after history/judgment revision while retaining both pins', async () => {
    const props = setup(); const { rerender } = render(<EvaluationComparisonPanel {...props} />); pins();
    fireEvent.click(screen.getByRole('button', { name: 'Compare evaluation reports' })); await screen.findByLabelText('Evaluation comparison report');
    rerender(<EvaluationComparisonPanel {...props} revision={1} />);
    expect(screen.queryByLabelText('Evaluation comparison report')).toBeNull();
    expect((screen.getByLabelText('Baseline evaluation ID') as HTMLInputElement).value).toBe(baselineId);
    expect((screen.getByLabelText('Candidate evaluation ID') as HTMLInputElement).value).toBe(candidateId);
    expect(screen.getByRole('status').textContent).toContain('judgments changed');
  });

  it('aborts obsolete reads on changed pins, ignores late results and supports cancellation', async () => {
    const props = setup(); let finish!: (value: EvaluationComparison) => void;
    vi.mocked(props.api.compareEvaluations).mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    const { unmount } = render(<EvaluationComparisonPanel {...props} />); pins();
    fireEvent.click(screen.getByRole('button', { name: 'Compare evaluation reports' }));
    const signal = vi.mocked(props.api.compareEvaluations).mock.calls[0][2]!;
    fireEvent.click(screen.getByRole('button', { name: 'Swap evaluations' })); expect(signal.aborted).toBe(true);
    await act(async () => finish(evaluationComparison()));
    expect(screen.queryByLabelText('Evaluation comparison report')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Compare evaluation reports' }));
    const second = vi.mocked(props.api.compareEvaluations).mock.calls[1][2]!;
    fireEvent.click(screen.getByRole('button', { name: 'Cancel evaluation comparison' })); expect(second.aborted).toBe(true);
    unmount(); expect(props.onError).not.toHaveBeenCalled();
  });

  it('clears an old report when a compared evaluation has been deleted', async () => {
    const props = setup(); render(<EvaluationComparisonPanel {...props} />); pins();
    fireEvent.click(screen.getByRole('button', { name: 'Compare evaluation reports' })); await screen.findByLabelText('Evaluation comparison report');
    vi.mocked(props.api.compareEvaluations).mockRejectedValue(new ApiError('EVALUATION_NOT_FOUND', 'Evaluation job not found.', 404));
    fireEvent.click(screen.getByRole('button', { name: 'Compare evaluation reports' }));
    await screen.findByText('Evaluation job not found.'); expect(screen.queryByLabelText('Evaluation comparison report')).toBeNull();
    await waitFor(() => expect(props.onError).toHaveBeenCalledWith(expect.objectContaining({ code: 'EVALUATION_NOT_FOUND' })));
  });

  it('refuses mismatched identities, denominator changes, false deltas and invented quality readiness', () => {
    const invalids = [
      (value: EvaluationComparison) => { value.candidate.id = baselineId; },
      (value: EvaluationComparison) => { value.selected_cases = 2; },
      (value: EvaluationComparison) => { value.candidate.metrics.known_issues = 2; },
      (value: EvaluationComparison) => { value.structural_deltas[0].delta = 99; },
      (value: EvaluationComparison) => { value.quality_deltas[0].delta = 0; },
      (value: EvaluationComparison) => { value.quality_comparable = true; },
    ];
    for (const change of invalids) { const value = structuredClone(evaluationComparison()); change(value); expect(() => validateEvaluationComparison(value, baselineId, candidateId)).toThrow(/does not match/); }
    expect(() => validateEvaluationComparison(evaluationComparison(), baselineId, candidateId)).not.toThrow();
  });

  it('requires distinct IDs and retains pins when browsing another selected run', () => {
    const props = setup(); const { rerender } = render(<EvaluationComparisonPanel {...props} />); pins();
    rerender(<EvaluationComparisonPanel {...props} selected={{ ...job, id: candidateId }} />);
    expect((screen.getByLabelText('Baseline evaluation ID') as HTMLInputElement).value).toBe(baselineId);
    fireEvent.change(screen.getByLabelText('Candidate evaluation ID'), { target: { value: baselineId } });
    expect(screen.getByRole('button', { name: 'Compare evaluation reports' }).hasAttribute('disabled')).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Clear evaluation comparison' }));
    expect((screen.getByLabelText('Baseline evaluation ID') as HTMLInputElement).value).toBe('');
  });
});
