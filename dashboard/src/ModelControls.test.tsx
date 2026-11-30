import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { ApiClient, ApiError, type ProviderReadiness } from './api';
import { ModelControls } from './ModelControls';

const listed: ProviderReadiness = { provider: 'local_model', state: 'model_not_selected', runtime_url: 'http://127.0.0.1:11434', runtime_version: 'fixture', selected_model: null, models: [{ name: 'fixture-code:1', digest: 'a'.repeat(64), size_bytes: 1024 }] };

it('requires local-only confirmation, explicit model selection and an exact-model readiness check', async () => {
  const api = new ApiClient(); const onOptions = vi.fn();
  vi.spyOn(api, 'inspectModel').mockResolvedValueOnce(listed).mockResolvedValue({ ...listed, state: 'ready', selected_model: 'fixture-code:1' });
  render(<ModelControls api={api} onOptions={onOptions} onError={vi.fn()} disabled={false} />);
  expect((screen.getByRole('button', { name: 'List installed local models' }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox')); fireEvent.click(screen.getByRole('button', { name: 'List installed local models' }));
  const select = await screen.findByLabelText('Installed model'); expect((select as HTMLSelectElement).value).toBe('');
  fireEvent.change(select, { target: { value: 'fixture-code:1' } });
  expect(onOptions).not.toHaveBeenCalledWith(expect.objectContaining({ model: 'fixture-code:1' }));
  fireEvent.click(screen.getByRole('button', { name: 'Check selected model' }));
  await waitFor(() => expect(onOptions).toHaveBeenCalledWith(expect.objectContaining({ model: 'fixture-code:1', local_only: true })));
  fireEvent.change(screen.getByLabelText('Model deadline in seconds'), { target: { value: '60' } });
  await waitFor(() => expect(onOptions).toHaveBeenLastCalledWith(null));
});

it('discards stale readiness after configuration changes and reports runtime failure', async () => {
  const api = new ApiClient(); const onOptions = vi.fn(); const onError = vi.fn();
  let finish!: (value: ProviderReadiness) => void;
  vi.spyOn(api, 'inspectModel').mockReturnValueOnce(new Promise(resolve => { finish = resolve; })).mockRejectedValue(new ApiError('MODEL_RUNTIME_UNAVAILABLE', 'Runtime absent'));
  render(<ModelControls api={api} onOptions={onOptions} onError={onError} disabled={false} />);
  fireEvent.click(screen.getByRole('checkbox')); fireEvent.click(screen.getByRole('button', { name: 'List installed local models' }));
  fireEvent.change(screen.getByLabelText('Local runtime origin'), { target: { value: 'http://127.0.0.1:11435' } });
  finish(listed); await waitFor(() => expect(screen.queryByLabelText('Installed model')).toBeNull());
  fireEvent.click(screen.getByRole('button', { name: 'List installed local models' }));
  await screen.findByText('Runtime absent'); expect(onError).toHaveBeenCalled();
});
