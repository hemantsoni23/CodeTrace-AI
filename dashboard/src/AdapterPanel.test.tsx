import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { AdapterPanel } from './AdapterPanel';
import { ApiClient, type AdapterCapabilities, type CodexHookInspection, type Repository } from './api';

const id = '11111111-1111-4111-8111-111111111111';
const repository: Repository = { id, name: 'Demo', root: '/tmp/demo', exclusions: [], limits: { max_files: 20, max_file_bytes: 524288, max_context_bytes: 204800 }, is_active: true, created_at: '', updated_at: '' };
const capabilities: AdapterCapabilities = { items: [{ id: 'codex_hooks', agent_name: 'Codex', state: 'capture_not_validated', supported: false, enabled: false, runtime_detection: 'not_performed', reviewed_at: '2026-12-01', reviewed_cli_version: '0.171.0-alpha.13.2', sources: [], tool_paths: [{ path: 'apply_patch', status: 'documented_hooks', limitation: 'No live capture validated.' }], limitations: ['Inspection never enables capture.'] }] };
const inspection: CodexHookInspection = { repository_id: id, adapter_id: 'codex_hooks', input_origin: 'supplied_example', capture_verified: false, source_attribution: 'unknown', status: 'recognized_format', hook_event_name: 'PostToolUse', tool_name: 'apply_patch', supplied_model_name: null, session_id_hash: 'a'.repeat(64), invocation_id_hash: 'b'.repeat(64), candidates: [{ path: 'sample.py', operation_hint: 'update' }], has_tool_response: true, omissions: [], limitations: ['Format is not evidence.'] };
function setup() {
  const api = new ApiClient(), onError = vi.fn();
  vi.spyOn(api, 'adapters').mockResolvedValue(capabilities);
  vi.spyOn(api, 'inspectCodexHook').mockResolvedValue(inspection);
  return { api, props: { api, repository, onError } };
}

it('shows an inactive assessment and inspects an explicit synthetic example without retaining raw input', async () => {
  const { api, props } = setup(); render(<AdapterPanel {...props} />);
  await screen.findByText(/capture_not_validated/);
  fireEvent.click(screen.getByText('Inspect a Codex hook example', { exact: true }));
  fireEvent.click(screen.getByRole('button', { name: 'Load synthetic hook example' }));
  expect((screen.getByLabelText('Hook example JSON') as HTMLTextAreaElement).value).toContain(repository.root);
  fireEvent.click(screen.getByRole('button', { name: 'Inspect hook example' }));
  await screen.findByRole('region', { name: 'Hook example inspection' });
  expect(vi.mocked(api.inspectCodexHook).mock.calls[0][1].cwd).toBe(repository.root);
  expect(screen.getByText(/Supplied model: unknown/)).toBeTruthy();
  expect((screen.getByLabelText('Hook example JSON') as HTMLTextAreaElement).value).toBe('');
  expect(screen.getByText(/source unknown · capture verified: false/)).toBeTruthy();
});

it('rejects malformed or oversized examples locally without echoing raw content', async () => {
  const { api, props } = setup(); render(<AdapterPanel {...props} />);
  fireEvent.click(screen.getByText('Inspect a Codex hook example', { exact: true }));
  fireEvent.change(screen.getByLabelText('Hook example JSON'), { target: { value: 'private malformed value' } });
  fireEvent.click(screen.getByRole('button', { name: 'Inspect hook example' }));
  await screen.findByText('Enter a JSON object. Invalid input is not echoed.'); expect(api.inspectCodexHook).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Hook example JSON'), { target: { value: JSON.stringify({ model: '日'.repeat(6000) }) } });
  fireEvent.click(screen.getByRole('button', { name: 'Inspect hook example' }));
  await screen.findByText('Use a JSON example no larger than 16 KiB.'); expect(api.inspectCodexHook).not.toHaveBeenCalled();
});

it('cancels stale inspection on input changes and renders returned model metadata as text', async () => {
  const { api, props } = setup(); let finish!: (value: CodexHookInspection) => void;
  vi.mocked(api.inspectCodexHook).mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
  const { container } = render(<AdapterPanel {...props} />);
  fireEvent.click(screen.getByText('Inspect a Codex hook example', { exact: true }));
  fireEvent.click(screen.getByRole('button', { name: 'Load synthetic hook example' }));
  fireEvent.click(screen.getByRole('button', { name: 'Inspect hook example' }));
  await waitFor(() => expect(api.inspectCodexHook).toHaveBeenCalledTimes(1));
  const signal = vi.mocked(api.inspectCodexHook).mock.calls[0][2]!;
  fireEvent.change(screen.getByLabelText('Hook example JSON'), { target: { value: '{}' } });
  expect(signal.aborted).toBe(true); finish(inspection);
  expect(screen.queryByRole('region', { name: 'Hook example inspection' })).toBeNull();
  vi.mocked(api.inspectCodexHook).mockResolvedValue({ ...inspection, supplied_model_name: '<img src=x onerror=alert(1)>' });
  fireEvent.click(screen.getByRole('button', { name: 'Inspect hook example' }));
  await screen.findByText(/Supplied model: <img/); expect(container.querySelector('img')).toBeNull();
});
