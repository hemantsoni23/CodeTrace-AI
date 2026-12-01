import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type IndexedSource, type SearchPage } from './api';
import { SearchPanel } from './SearchPanel';

const id = '11111111-1111-4111-8111-111111111111', generation = '22222222-2222-4222-8222-222222222222';
const page: SearchPage = { repository_id: id, generation_id: generation, query: 'work', kind: 'all', freshness: 'not_checked', total: 21, limit: 20, offset: 0, limitations: [], items: [{ path: 'sample.py', content_hash: 'a'.repeat(64), kind: 'symbol', symbol: 'work', line_start: 1, line_end: 2, score: 120, reasons: ['Definition match'] }] };
const source: IndexedSource = { repository_id: id, generation_id: generation, path: 'sample.py', content_hash: 'a'.repeat(64), source_scope: 'saved_worktree', freshness: 'matched_at_read', line_start: 1, line_end: 2, lines: [{ line: 1, text: 'def work():' }, { line: 2, text: '    return "<img src=x onerror=alert(1)>"' }], truncated: false };

function setup() {
  const api = new ApiClient(); vi.spyOn(api, 'search').mockResolvedValue(page); vi.spyOn(api, 'indexedSource').mockResolvedValue(source);
  return { api, props: { api, repositoryId: id, onError: vi.fn() } };
}

it('opens escaped checked source and removes it when a later hash check fails', async () => {
  const { api, props } = setup(); const { container } = render(<SearchPanel {...props} />);
  fireEvent.change(screen.getByLabelText('Search query'), { target: { value: 'work' } }); fireEvent.click(screen.getByRole('button', { name: 'Search index' }));
  fireEvent.click(await screen.findByRole('button', { name: /Open checked source/ }));
  await screen.findByRole('region', { name: 'Checked source excerpt' }); expect(container.querySelector('img')).toBeNull();
  vi.mocked(api.indexedSource).mockRejectedValue(new ApiError('SOURCE_CHANGED', 'Saved source changed', 409));
  fireEvent.click(screen.getByRole('button', { name: /Open checked source/ }));
  await screen.findByText('Saved source changed'); expect(screen.queryByRole('region', { name: 'Checked source excerpt' })).toBeNull();
  expect(props.onError).toHaveBeenCalled();
});

it('pages the submitted query and aborts pending source reads on unmount', async () => {
  const { api, props } = setup(); let finish!: (value: IndexedSource) => void;
  vi.mocked(api.indexedSource).mockReturnValue(new Promise(resolve => { finish = resolve; }));
  const { unmount } = render(<SearchPanel {...props} />);
  fireEvent.change(screen.getByLabelText('Search query'), { target: { value: 'work' } }); fireEvent.click(screen.getByRole('button', { name: 'Search index' }));
  await screen.findByText(/21 result/);
  fireEvent.change(screen.getByLabelText('Search query'), { target: { value: 'edited but not submitted' } });
  fireEvent.click(screen.getByRole('button', { name: 'Next search results' }));
  await waitFor(() => expect(api.search).toHaveBeenLastCalledWith(id, 'work', 'all', 20, expect.any(AbortSignal)));
  fireEvent.click(screen.getByRole('button', { name: /Open checked source/ }));
  const signal = vi.mocked(api.indexedSource).mock.calls[0][6]!; unmount(); expect(signal.aborted).toBe(true); finish(source);
});
