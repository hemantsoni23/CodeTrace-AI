import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type IndexStatus, type IndexedFile, type Repository } from './api';
import { IndexPanel } from './IndexPanel';

const id = '11111111-1111-4111-8111-111111111111';
const generation = '22222222-2222-4222-8222-222222222222';
const repository: Repository = { id, name: 'Demo', root: '/tmp/demo', exclusions: [], limits: { max_files: 20, max_file_bytes: 524288, max_context_bytes: 204800 }, is_active: true, created_at: '', updated_at: '' };
const file: IndexedFile = { terms_count: 0, terms: [], repository_id: id, generation_id: generation, path: 'sample.py', content_hash: 'a'.repeat(64), extractor_version: 'fixture-ast-1', status: 'indexed', byte_count: 30, line_count: 2, symbols_count: 1, imports_count: 0, references_count: 0, limitations: [], symbols: [{ name: '<img src=x onerror=alert(1)>', qualified_name: '<img src=x onerror=alert(1)>', parent: null, kind: 'function', line_start: 1, definition_line: 1, line_end: 2 }], imports: [], references: [] };
const result: NonNullable<IndexStatus['result']> = { generation_id: generation, snapshot_hash: 'b'.repeat(64), extractor_version: 'fixture-ast-1', files_considered: 1, files_stored: 1, files_parsed: 1, files_reused: 0, files_removed: 0, files_skipped: 0, parse_errors: 0, files_omitted: 0, excluded_paths: 0, bytes_read: 30, symbols: 1, imports: 0, references: 0, partial: false, limitations: ['Syntactic candidates only.'] };
const status: IndexStatus = { repository_id: id, source: 'saved_worktree', freshness: 'not_checked', indexed_at: '2026-11-30T00:00:00Z', result, latest_job: null };

function setup(value = status) {
  const api = new ApiClient();
  vi.spyOn(api, 'indexStatus').mockResolvedValue(value);
  vi.spyOn(api, 'indexFiles').mockResolvedValue({ repository_id: id, generation_id: generation, items: [file], total: 1, limit: 20, offset: 0 });
  vi.spyOn(api, 'indexFile').mockResolvedValue(file);
  return { api, props: { api, repository, onError: vi.fn() } };
}

it('renders historical metadata safely and checks the returned generation identity', async () => {
  const { api, props } = setup(); const { container } = render(<IndexPanel {...props} />);
  fireEvent.click(await screen.findByRole('button', { name: /sample.py/ }));
  await screen.findByText(file.symbols[0].name); expect(container.querySelector('img')).toBeNull();
  expect(screen.getByText(/Current file freshness has not been checked/)).toBeTruthy();
  vi.mocked(api.indexFile).mockResolvedValue({ ...file, generation_id: id });
  fireEvent.click(screen.getByRole('button', { name: /sample.py/ }));
  await screen.findByText(/Index generation changed/);
  expect(screen.queryByText(file.symbols[0].name)).toBeNull();
});

it('keeps the submission key after an ambiguous error until successful acceptance', async () => {
  const { api, props } = setup();
  vi.spyOn(api, 'startIndex').mockRejectedValueOnce(new ApiError('SERVICE_UNAVAILABLE', 'Retry inspection')).mockResolvedValue({} as never);
  render(<IndexPanel {...props} />);
  const button = await screen.findByRole('button', { name: 'Refresh Python index' });
  await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(button); await screen.findByText('Retry inspection');
  fireEvent.click(button); await waitFor(() => expect(api.startIndex).toHaveBeenCalledTimes(2));
  expect(vi.mocked(api.startIndex).mock.calls[0][1]).toBe(vi.mocked(api.startIndex).mock.calls[1][1]);
});

it('discards a late file response after unmount and stops outstanding reads', async () => {
  const { api, props } = setup();
  let finish!: (value: IndexedFile) => void;
  vi.mocked(api.indexFile).mockReturnValue(new Promise(resolve => { finish = resolve; }));
  const { unmount } = render(<IndexPanel {...props} />);
  fireEvent.click(await screen.findByRole('button', { name: /sample.py/ }));
  const signal = vi.mocked(api.indexFile).mock.calls[0][2]!;
  unmount(); expect(signal.aborted).toBe(true); finish(file);
  expect(props.onError).not.toHaveBeenCalled();
});

it('keeps the previous generation visible after a failed refresh and permits explicit retry', async () => {
  const failed: IndexStatus = { ...status, latest_job: { id: generation, repository_id: id, kind: 'index', source: 'saved_worktree', status: 'failed', stage: null, options: { untracked_paths: [], limits: { max_files: 1000, max_file_bytes: 524288, max_total_bytes: 16777216, timeout_seconds: 60 } }, exclusions: [], processed_files: 0, total_files: 1, cancel_requested: false, retry_of: null, created_at: '', started_at: null, finished_at: null, error_code: 'INDEX_INPUTS_CHANGED', error_message: 'Saved files changed.', result: null } };
  const { api, props } = setup(failed);
  vi.spyOn(api, 'changeIndex').mockResolvedValue(failed.latest_job!);
  render(<IndexPanel {...props} />);
  await screen.findByText(/Saved files changed/);
  expect(await screen.findByRole('button', { name: /sample.py/ })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Retry index with current saved files' }));
  await waitFor(() => expect(api.changeIndex).toHaveBeenCalledWith(generation, 'retry', expect.any(String)));
});
