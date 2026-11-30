import { useEffect, useRef, useState } from 'react';
import { ApiClient, errorText, type LocalModelOptions, type ProviderReadiness } from './api';

export function ModelControls({ api, onOptions, onError, disabled }: {
  api: ApiClient; onOptions: (value: LocalModelOptions | null) => void; onError: (error: unknown) => void; disabled: boolean;
}) {
  const [origin, setOrigin] = useState('http://127.0.0.1:11434');
  const [confirmed, setConfirmed] = useState(false);
  const [model, setModel] = useState('');
  const [readiness, setReadiness] = useState<ProviderReadiness | null>(null);
  const [timeout, setTimeoutSeconds] = useState(90);
  const [budget, setBudget] = useState(8192);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const request = useRef<AbortController | null>(null);
  const generation = useRef(0);
  useEffect(() => {
    generation.current++; request.current?.abort(); setLoading(false); setReadiness(null); setError(''); setModel(''); onOptions(null);
    return () => request.current?.abort();
  }, [origin, confirmed, onOptions]);
  useEffect(() => { generation.current++; request.current?.abort(); setLoading(false); onOptions(null); setReadiness(value => value ? { ...value, state: 'model_not_selected' } : null); }, [model, timeout, budget, onOptions]);
  async function inspect() {
    const epoch = ++generation.current;
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setLoading(true); setError(''); onOptions(null);
    try {
      const value = await api.inspectModel({ runtime_url: origin, local_only: true, model: model || null }, controller.signal);
      if (controller.signal.aborted || epoch !== generation.current) return;
      setReadiness(value);
      if (value.state === 'ready' && model && Number.isInteger(timeout) && timeout >= 5 && timeout <= 120 && Number.isInteger(budget) && budget >= 1024 && budget <= 16384) {
        onOptions({ runtime_url: origin, model, local_only: true, timeout_seconds: timeout, max_context_bytes: budget });
      }
    } catch (error) {
      if (!controller.signal.aborted && epoch === generation.current) { setReadiness(null); setError(errorText(error)); onError(error); }
    } finally { if (!controller.signal.aborted && epoch === generation.current) setLoading(false); }
  }
  function changeModel(value: string) { generation.current++; request.current?.abort(); setLoading(false); setModel(value); setReadiness(current => current ? { ...current, state: 'model_not_selected' } : null); }
  return <fieldset disabled={disabled} className="model-controls"><legend>Explicit local-model configuration</legend>
    <p>Bounded saved code is sent to this local runtime. Validated suggestion text may quote source and is retained in history. No runtime/model download or provider fallback occurs.</p>
    <label>Local runtime origin<input value={origin} onChange={event => setOrigin(event.target.value)} /></label>
    <label className="check"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />I configured and trust this runtime with cloud features disabled.</label>
    <button type="button" disabled={!confirmed || loading} onClick={() => void inspect()}>{loading ? 'Inspecting runtime…' : model ? 'Check selected model' : 'List installed local models'}</button>
    {error && <p role="alert" className="notice error">{error}</p>}
    {readiness && <>
      <p role="status">Runtime {readiness.runtime_version} · {readiness.state.replaceAll('_', ' ')}</p>
      <label>Installed model<select value={model} onChange={event => changeModel(event.target.value)}><option value="">Choose an exact installed tag</option>{(readiness.models ?? []).map(item => <option key={item.name} value={item.name}>{item.name} · {(item.size_bytes / 1e9).toFixed(1)} GB</option>)}</select></label>
      {!readiness.models?.length && <p>No supported installed GGUF models were found. Install a model separately; CodeTrace will not select or download one.</p>}
    </>}
    <div className="history-filters"><label>Model deadline in seconds<input type="number" min={5} max={120} value={timeout} onChange={event => setTimeoutSeconds(Number(event.target.value))} /></label>
      <label>Context budget in bytes<input type="number" min={1024} max={16384} value={budget} onChange={event => setBudget(Number(event.target.value))} /></label></div>
    <p className="footnote">Choose a model, then check it before submission. Changing settings requires another check. Runtime readiness is metadata, not a quality or memory-fit guarantee. Deterministic review remains available without a model.</p>
  </fieldset>;
}
