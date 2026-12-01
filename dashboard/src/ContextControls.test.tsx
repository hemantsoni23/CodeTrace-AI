import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { ApiClient, type ContextPreview } from './api';
import { ContextControls } from './ContextControls';

const id = '11111111-1111-4111-8111-111111111111';
const preview: ContextPreview = { repository_id: id, scope: 'unstaged', snapshot_hash: 'a'.repeat(64), selection: { requested: 'related', effective: 'related', input_bytes: 700, related_files: 1, generation_id: id, items: [{ path: 'helpers.py', content_hash: 'b'.repeat(64), source_scope: 'saved_worktree', role: 'related_candidate', line_start: 1, line_end: 2, reasons: ['Identifier overlap'], truncated: false, generation_id: id }], skipped: [], limitations: ['Candidates are unresolved.'] }, model_input: { files: [{ path: 'sample.py', after: [{ line: 1, text: 'value = "<img src=x onerror=alert(1)>"' }] }], related: [] } };
function setup() {
  const api = new ApiClient(); vi.spyOn(api, 'previewContext').mockResolvedValue(preview);
  return { api, props: { api, repositoryId: id, scope: 'unstaged' as const, paths: [], snapshotHash: null, options: { mode: 'related' as const, max_related_files: 3 }, onOptions: vi.fn(), budget: 8192, disabled: false, onError: vi.fn() } };
}

it('previews without a model, escapes source and discards preview when bounds change', async () => {
  const { api, props } = setup(); const { container, rerender } = render(<ContextControls {...props} />);
  fireEvent.click(screen.getByRole('button', { name: 'Preview review context' }));
  await screen.findByRole('region', { name: 'Review context preview' });
  expect(api.previewContext).toHaveBeenCalledWith(id, expect.objectContaining({ context: props.options, max_bytes: 8192 }), expect.any(AbortSignal));
  expect(container.querySelector('img')).toBeNull();
  rerender(<ContextControls {...props} budget={1024} />);
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Review context preview' })).toBeNull());
});

it('ignores a late response after selecting a different saved scope', async () => {
  const { api, props } = setup(); let finish!: (value: ContextPreview) => void;
  vi.mocked(api.previewContext).mockReturnValue(new Promise(resolve => { finish = resolve; }));
  const { rerender } = render(<ContextControls {...props} />);
  fireEvent.click(screen.getByRole('button', { name: 'Preview review context' }));
  const signal = vi.mocked(api.previewContext).mock.calls[0][2]!;
  rerender(<ContextControls {...props} scope="staged" />); expect(signal.aborted).toBe(true); finish(preview);
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Review context preview' })).toBeNull());
});
