import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type ProvenanceReport, type Repository, type SourceLabel } from './api';
import { ProvenancePanel, ReviewSourceLabels, SourceLabelEvidence } from './ProvenancePanel';

const id = '11111111-1111-4111-8111-111111111111', hash = 'a'.repeat(64);
const repository: Repository = { id, name: 'Demo', root: '/tmp/demo', exclusions: [], limits: { max_files: 20, max_file_bytes: 524288, max_context_bytes: 204800 }, is_active: true, created_at: '', updated_at: '' };
const report: ProvenanceReport = { repository_id: id, scope: 'unstaged', paths: [], snapshot_hash: hash, captured_at: '2026-12-01T00:00:00Z', freshness: 'matched_at_capture', adapter_state: 'unavailable', limitations: ['Self-reports, not proof.'], files: [{ path: 'sample.py', content_hash: 'b'.repeat(64), source_attribution: 'unknown', status: 'unknown', labelable: true, ranges: [{ start: 4, end: 5, source_attribution: 'unknown', status: 'unknown', label_ids: [] }], labels: [], events: [], limitations: [] }] };
const label: SourceLabel = { id: '22222222-2222-4222-8222-222222222222', repository_id: id, scope: 'unstaged', paths: [], snapshot_hash: hash, path: 'sample.py', label: 'user_labelled_ai', range: { start: 4, end: 5 }, content_hash: 'b'.repeat(64), created_at: '2026-12-01T00:00:00Z', source: 'user_action' };
function setup() {
  const api = new ApiClient(), onError = vi.fn();
  vi.spyOn(api, 'provenance').mockResolvedValue(report);
  vi.spyOn(api, 'adapters').mockResolvedValue({ items: [] });
  vi.spyOn(api, 'sourceLabels').mockResolvedValue({ repository_id: id, items: [label], total: 1, limit: 20, offset: 0 });
  vi.spyOn(api, 'labelSource').mockResolvedValue(label);
  vi.spyOn(api, 'deleteSourceLabel').mockResolvedValue({ id: label.id, deleted: true });
  return { api, onError, props: { api, repository, onError } };
}

it('binds a user label to the captured scope/hash/range and confirms deletion separately', async () => {
  const { api, props } = setup(); render(<ProvenancePanel {...props} />);
  const target = await screen.findByLabelText('Label target'); fireEvent.change(target, { target: { value: '0' } });
  fireEvent.click(screen.getByRole('button', { name: 'Label as AI-assisted' }));
  await waitFor(() => expect(api.labelSource).toHaveBeenCalledTimes(1));
  expect(vi.mocked(api.labelSource).mock.calls[0][0]).toEqual({ repository_id: id, scope: 'unstaged', paths: [], snapshot_hash: hash, path: 'sample.py', range: { start: 4, end: 5 }, label: 'user_labelled_ai' });
  fireEvent.click(await screen.findByRole('button', { name: /Remove label ·/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Cancel label removal' })); expect(api.deleteSourceLabel).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: /Remove label ·/ })); fireEvent.click(screen.getByRole('button', { name: 'Confirm label removal' }));
  await waitFor(() => expect(api.deleteSourceLabel).toHaveBeenCalledTimes(1));
});

it('refuses stale submission without retrying or retaining the old snapshot controls', async () => {
  const { api, props, onError } = setup(); vi.mocked(api.labelSource).mockRejectedValue(new ApiError('SNAPSHOT_CHANGED', 'Refresh changed snapshot.', 409));
  render(<ProvenancePanel {...props} />); await screen.findByLabelText('Label target');
  fireEvent.click(screen.getByRole('button', { name: 'Label as human' }));
  await screen.findByText('Refresh changed snapshot.'); expect(api.labelSource).toHaveBeenCalledTimes(1);
  expect(screen.queryByLabelText('Label target')).toBeNull(); expect(onError).toHaveBeenCalledTimes(1);
});

it('aborts obsolete scope reads and ignores late evidence after unmount', async () => {
  const { api, props } = setup(); let finish!: (value: ProvenanceReport) => void;
  vi.mocked(api.provenance).mockReturnValue(new Promise(resolve => { finish = resolve; }));
  const { unmount } = render(<ProvenancePanel {...props} />);
  const first = vi.mocked(api.provenance).mock.calls[0][4]!;
  fireEvent.change(screen.getByLabelText('Provenance scope'), { target: { value: 'staged' } }); expect(first.aborted).toBe(true);
  const last = vi.mocked(api.provenance).mock.calls.at(-1)![4]!; unmount(); expect(last.aborted).toBe(true); finish(report);
  expect(props.onError).not.toHaveBeenCalled();
});

it('renders conflicting labels and fixture identities as escaped evidence without model inference', () => {
  const file = { ...report.files[0], status: 'conflicting' as const, events: [{ origin: 'fixture' as const, scope: 'unstaged' as const, snapshot_hash: hash, mapping_status: 'exact_file' as const, notes: ['Synthetic evidence only.'], event: { event_id: label.id, workspace_id: id, relative_path: 'sample.py', adapter: 'fixture', adapter_version: '1', observed_at: label.created_at, event_kind: 'replace' as const, agent_name: '<img src=x onerror=alert(1)>', model_name: null } }] };
  const { container } = render(<SourceLabelEvidence file={file} />);
  expect(screen.getByText('unknown', { exact: true })).toBeTruthy(); expect(screen.getByText(/Model: unknown/)).toBeTruthy();
  expect(container.querySelector('img')).toBeNull(); expect(container.textContent).toContain('conflicting');
});

it('requests labels using the original review fingerprint and explicit untracked paths', async () => {
  const { api, onError } = setup(); const job = { id, repository_id: id, scope: 'untracked', paths: ['sample.py', 'other.py'], snapshot_hash: hash } as never;
  render(<ReviewSourceLabels api={api} job={job} path="sample.py" onError={onError} />);
  fireEvent.click(screen.getByRole('button', { name: 'Inspect source labels · sample.py' }));
  await waitFor(() => expect(api.provenance).toHaveBeenCalledWith(id, 'untracked', ['sample.py', 'other.py'], hash, expect.any(AbortSignal)));
});
