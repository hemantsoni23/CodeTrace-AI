import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type Changes, type DiffFile, type RepositoryDetail } from './api';
import { ChangesView } from './ChangesView';
import { DiffViewer } from './DiffViewer';

const repository: RepositoryDetail = { id: 'fixture', name: 'Demo', root: '/tmp/demo', branch: 'main', head: null,
  exclusions: [], limits: { max_files: 20, max_file_bytes: 524288, max_context_bytes: 204800 },
  is_active: true, created_at: '', updated_at: '' };
const file: DiffFile = { path: 'sample.py', old_path: null, status: 'modified', before: 'value = 1\n',
  after: '<img src=x onerror=alert(1)>\n', diff: '-value = 1\n+<img src=x onerror=alert(1)>',
  added_lines: [1], removed_lines: [1], target_hash: 'a'.repeat(64), additions: 1, deletions: 1,
  hunks: [{ old_start: 1, old_count: 1, new_start: 1, new_count: 1 }], skip_reason: null };
const changes: Changes = { repository_id: 'fixture', scope: 'unstaged', base_ref: null,
  snapshot_hash: 'a'.repeat(64), captured_at: '2026-11-28T00:00:00Z', limits: repository.limits,
  limitations: [], untracked: ['new helper.py'], files: [file] };

function setup() {
  const api = new ApiClient();
  vi.spyOn(api, 'detail').mockResolvedValue(repository);
  vi.spyOn(api, 'changes').mockResolvedValue(changes);
  vi.spyOn(api, 'diff').mockResolvedValue({ ...changes, files: [file] });
  const onError = vi.fn();
  return { api, onError };
}

describe('saved changes', () => {
  it('renders malicious source as text with navigable old/new ranges', () => {
    const { container } = render(<DiffViewer file={file} />);
    expect(container.querySelector('img')).toBeNull();
    expect(screen.getByLabelText('After range 1').textContent).toContain('<img src=x onerror=alert(1)>');
    expect(screen.getByRole('link', { name: 'Old 1,1 / New 1,1' }).getAttribute('href')).toBe('#hunk-0');
  });

  it('requires a refresh after a snapshot precondition fails and hides old source', async () => {
    const { api, onError } = setup();
    vi.mocked(api.diff).mockRejectedValue(new ApiError('SNAPSHOT_CHANGED', 'Saved scope changed.', 409));
    render(<ChangesView api={api} repository={repository} onError={onError} onRemove={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: /sample.py/ }));
    expect(await screen.findByText(/Refresh changes before opening/)).toBeTruthy();
    expect((screen.getByRole('button', { name: /sample.py/ }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByLabelText('After range 1')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh changes' }));
    await waitFor(() => expect((screen.getByRole('button', { name: /sample.py/ }) as HTMLButtonElement).disabled).toBe(false));
  });

  it('lists untracked candidates without reading them until explicitly selected', async () => {
    const { api, onError } = setup();
    render(<ChangesView api={api} repository={repository} onError={onError} onRemove={vi.fn()} />);
    await screen.findByRole('button', { name: /sample.py/ });
    fireEvent.click(screen.getByRole('button', { name: 'Untracked' }));
    const candidate = await screen.findByRole('button', { name: 'new helper.py' });
    expect(api.diff).not.toHaveBeenCalled();
    fireEvent.click(candidate);
    await waitFor(() => expect(api.diff).toHaveBeenCalledWith('fixture', 'untracked', null, 'new helper.py', expect.any(AbortSignal)));
  });

  it('discards a late response after switching scopes', async () => {
    const { api, onError } = setup();
    let finish!: (value: Changes) => void;
    vi.mocked(api.changes).mockReturnValueOnce(new Promise(resolve => { finish = resolve; }))
      .mockResolvedValue({ ...changes, scope: 'staged', files: [] });
    render(<ChangesView api={api} repository={repository} onError={onError} onRemove={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Staged' }));
    await screen.findByText('No changes in this scope.');
    finish(changes);
    await waitFor(() => expect(screen.queryByRole('button', { name: /sample.py/ })).toBeNull());
  });

  it('shows collection failures and passes session expiry to the parent', async () => {
    const { api, onError } = setup();
    vi.mocked(api.changes).mockRejectedValue(new ApiError('UNAUTHENTICATED', 'Session ended.', 401));
    render(<ChangesView api={api} repository={repository} onError={onError} onRemove={vi.fn()} />);
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(onError).toHaveBeenCalledWith(expect.objectContaining({ status: 401 }));
  });
});
