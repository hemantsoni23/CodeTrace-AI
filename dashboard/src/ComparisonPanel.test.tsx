import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type ReviewComparison } from './api';
import { ComparisonPanel } from './ComparisonPanel';
import { validateComparison } from './comparison';
import { baseline, candidate, comparison, diff, repository } from '../test/comparisonFixture';

function setup() {
  const api = new ApiClient();
  vi.spyOn(api, 'compareReviews').mockResolvedValue(structuredClone(comparison));
  vi.spyOn(api, 'job').mockResolvedValue(baseline);
  vi.spyOn(api, 'reviewEvidence').mockResolvedValue(diff);
  return { api, repositoryId: repository.id, selected: baseline, revision: 0, onOpenJob: vi.fn(), onError: vi.fn() };
}
function choose() {
  fireEvent.click(screen.getByRole('button', { name: 'Use selected review as baseline' }));
  fireEvent.change(screen.getByLabelText('Candidate review ID'), { target: { value: candidate.id } });
  fireEvent.click(screen.getByRole('button', { name: 'Compare reviews' }));
}

describe('saved comparison controls', () => {
  it('compares explicitly, retains pins across selection changes and escapes original metadata', async () => {
    const props = setup(); const view = render(<ComparisonPanel {...props} />);
    expect(props.api.compareReviews).not.toHaveBeenCalled(); choose();
    const result = await screen.findByRole('region', { name: 'Saved review comparison' });
    expect(result.textContent).toContain('0 added · 0 resolved · 1 persisting');
    expect(result.textContent).toContain(baseline.snapshot_hash);
    expect(view.container.querySelector('img')).toBeNull();
    view.rerender(<ComparisonPanel {...props} selected={candidate} />);
    expect((screen.getByLabelText('Baseline review ID') as HTMLInputElement).value).toBe(baseline.id);
    expect(screen.getByRole('region', { name: 'Saved review comparison' })).toBeTruthy();
    fireEvent.click(within(result).getByRole('button', { name: 'Open baseline review' }));
    expect(props.onOpenJob).toHaveBeenCalledWith(baseline.id);
    expect(props.api.compareReviews).toHaveBeenCalledTimes(1);
  });

  it('filters group display without changing full counts or separating paired members', async () => {
    const props = setup(); render(<ComparisonPanel {...props} />); choose();
    const result = await screen.findByRole('region', { name: 'Saved review comparison' });
    fireEvent.change(within(result).getByLabelText('Finding severity'), { target: { value: 'info' } });
    expect(within(result).getByText('No comparison groups match these filters.')).toBeTruthy();
    expect(result.textContent).toContain('1 persisting');
    fireEvent.click(within(result).getByRole('button', { name: 'Clear finding filters' }));
    expect(within(result).getAllByText(baseline.result!.findings![0].title)).toHaveLength(2);
    fireEvent.change(within(result).getByLabelText('Comparison group'), { target: { value: 'added' } });
    expect(result.textContent).toContain('Showing 0 of 1 groups');
    expect(props.api.compareReviews).toHaveBeenCalledTimes(1);
  });

  it('aborts obsolete responses on ID edits, cancellation, refresh and unmount', async () => {
    const props = setup(); let resolve!: (value: ReviewComparison) => void;
    vi.mocked(props.api.compareReviews).mockImplementationOnce(() => new Promise(done => { resolve = done; }));
    const view = render(<ComparisonPanel {...props} />); choose();
    const signal = vi.mocked(props.api.compareReviews).mock.calls[0][2]!;
    fireEvent.change(screen.getByLabelText('Candidate review ID'), { target: { value: baseline.id } });
    expect(signal.aborted).toBe(true); resolve(comparison);
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Saved review comparison' })).toBeNull());
    fireEvent.change(screen.getByLabelText('Candidate review ID'), { target: { value: candidate.id } });
    fireEvent.click(screen.getByRole('button', { name: 'Compare reviews' }));
    await screen.findByRole('region', { name: 'Saved review comparison' });
    view.rerender(<ComparisonPanel {...props} revision={1} />);
    expect(screen.queryByRole('region', { name: 'Saved review comparison' })).toBeNull();
    vi.mocked(props.api.compareReviews).mockImplementation(() => new Promise(() => {}));
    fireEvent.click(screen.getByRole('button', { name: 'Compare reviews' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel comparison request' }));
    expect(vi.mocked(props.api.compareReviews).mock.calls.at(-1)![2]!.aborted).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Compare reviews' }));
    view.unmount(); expect(vi.mocked(props.api.compareReviews).mock.calls.at(-1)![2]!.aborted).toBe(true);
  });

  it('rechecks the retained side and full untracked selection, clears stale source and invalidates deleted history', async () => {
    const props = setup(); render(<ComparisonPanel {...props} />); choose();
    const result = await screen.findByRole('region', { name: 'Saved review comparison' });
    const evidence = within(result).getByRole('button', { name: 'Check baseline evidence · sample.py:3' });
    fireEvent.click(evidence);
    await screen.findByRole('region', { name: 'Comparison finding evidence' });
    expect(props.api.job).toHaveBeenCalledWith(baseline.id, expect.any(AbortSignal));
    expect(props.api.reviewEvidence).toHaveBeenCalledWith(baseline, expect.any(AbortSignal));
    vi.mocked(props.api.reviewEvidence).mockRejectedValue(new ApiError('SNAPSHOT_CHANGED', 'Changed', 409));
    fireEvent.click(evidence); await screen.findByText(/Comparison evidence is stale/);
    expect(screen.queryByRole('region', { name: 'Comparison finding evidence' })).toBeNull();
    expect(screen.getByRole('region', { name: 'Saved review comparison' })).toBeTruthy();
    vi.mocked(props.api.job).mockRejectedValue(new ApiError('JOB_NOT_FOUND', 'Removed', 404));
    fireEvent.click(evidence); await screen.findByText(/A compared review was removed/);
    expect(screen.queryByRole('region', { name: 'Saved review comparison' })).toBeNull();
  });

  it('rejects swapped roles, foreign runs, invented references, inconsistent counts and duplicate membership', () => {
    validateComparison(comparison, repository.id, baseline.id, candidate.id);
    const broken = [
      { ...comparison, candidate_only: false }, { ...comparison, baseline: candidate },
      { ...comparison, candidate: { ...candidate, repository_id: 'foreign' } },
      { ...comparison, counts: { ...comparison.counts, persisting: 9 } },
      { ...comparison, groups: [] },
      { ...comparison, groups: [{ ...comparison.groups[0], candidate_finding_ids: [baseline.result!.findings![0].id] }] },
      { ...comparison, groups: [{ ...comparison.groups[0], baseline_finding_ids: [baseline.result!.findings![0].id, baseline.result!.findings![0].id] }] },
    ];
    for (const value of broken) expect(() => validateComparison(value as ReviewComparison, repository.id, baseline.id, candidate.id)).toThrow(/does not match/);
  });

  it('refuses identical IDs and removes an earlier report after an unavailable-run error', async () => {
    const props = setup(); render(<ComparisonPanel {...props} />); choose();
    await screen.findByRole('region', { name: 'Saved review comparison' });
    vi.mocked(props.api.compareReviews).mockRejectedValue(new ApiError('COMPARISON_NOT_COMPLETED', 'Both runs must complete', 409));
    fireEvent.click(screen.getByRole('button', { name: 'Compare reviews' }));
    await screen.findByText('Both runs must complete');
    expect(screen.queryByRole('region', { name: 'Saved review comparison' })).toBeNull();
    fireEvent.change(screen.getByLabelText('Candidate review ID'), { target: { value: baseline.id } });
    expect((screen.getByRole('button', { name: 'Compare reviews' }) as HTMLButtonElement).disabled).toBe(true);
  });
});
