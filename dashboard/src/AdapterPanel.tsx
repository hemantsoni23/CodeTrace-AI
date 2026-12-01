import { useEffect, useRef, useState } from 'react';
import { ApiClient, errorText, type AdapterCapabilities, type CodexHookInput, type CodexHookInspection, type Repository } from './api';

export function AdapterPanel({ api, repository, onError }: { api: ApiClient; repository: Repository; onError: (error: unknown) => void }) {
  const [capabilities, setCapabilities] = useState<AdapterCapabilities | null>(null), [error, setError] = useState('');
  const [input, setInput] = useState(''), [inspection, setInspection] = useState<CodexHookInspection | null>(null), [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    void api.adapters(controller.signal).then(value => { if (!controller.signal.aborted) setCapabilities(value); }).catch(failure => { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } });
    return () => { controller.abort(); request.current?.abort(); };
  }, [api, repository.id, onError]);
  function change(value: string) { request.current?.abort(); setBusy(false); setInput(value); setInspection(null); setError(''); }
  function example() {
    change(JSON.stringify({ hook_event_name: 'PostToolUse', session_id: 'synthetic-session', turn_id: 'synthetic-turn', tool_use_id: 'synthetic-tool', cwd: repository.root, tool_name: 'apply_patch', model: null, tool_input: { command: '*** Begin Patch\n*** Update File: sample.py\n@@\n-value = 1\n+value = 2\n*** End Patch' }, tool_response: { example: true } }, null, 2));
  }
  async function inspect() {
    let event: CodexHookInput;
    try {
      const value = JSON.parse(input);
      if (!value || Array.isArray(value) || typeof value !== 'object') throw new Error();
      if (new TextEncoder().encode(input).length > 16384) { setError('Use a JSON example no larger than 16 KiB.'); return; }
      event = value;
    } catch { setError('Enter a JSON object. Invalid input is not echoed.'); return; }
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setBusy(true); setError(''); setInspection(null);
    try { const value = await api.inspectCodexHook(repository.id, event, controller.signal); if (!controller.signal.aborted) { setInspection(value); setInput(''); } }
    catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <section className="panel adapter-panel" aria-labelledby="adapter-heading"><h2 id="adapter-heading">Provenance adapter support</h2>
    <p>Codex hooks are a candidate integration. Live capture is not validated or enabled; source attribution remains unknown.</p>
    {!capabilities && !error && <p role="status">Loading adapter assessment…</p>}
    {capabilities?.items.map(item => <article key={item.id}><p><strong>{item.agent_name}</strong> · {item.state} · enabled: {String(item.enabled)}</p>
      <p className="footnote">Assessment {item.reviewed_at} · schema export from CLI {item.reviewed_cli_version}. Your installed runtime has not been detected by this service.</p>
      <details><summary>Supported observation paths and limits</summary><ul>{item.tool_paths.map(path => <li key={path.path}><strong>{path.path}</strong> · {path.status}: {path.limitation}</li>)}</ul><ul>{item.limitations.map(note => <li key={note}>{note}</li>)}</ul></details></article>)}
    <details><summary>Inspect a Codex hook example</summary><p>This inspects supplied JSON without installing hooks, contacting Codex or storing an event. A recognized format does not verify tool success or changed source.</p>
      <div className="actions"><button type="button" onClick={example}>Load synthetic hook example</button></div>
      <label>Hook example JSON<textarea rows={8} maxLength={16384} value={input} onChange={event => change(event.target.value)} spellCheck={false} /></label>
      <button type="button" disabled={busy || !input.trim()} onClick={() => void inspect()}>{busy ? 'Inspecting example…' : 'Inspect hook example'}</button>
      {inspection && <section aria-label="Hook example inspection" className="source-label-evidence"><p>{inspection.status} · source {inspection.source_attribution} · capture verified: {String(inspection.capture_verified)}</p>
        <p>Supplied model: {inspection.supplied_model_name ?? 'unknown'} · {inspection.hook_event_name} · {inspection.tool_name}</p>
        <p className="footnote">Session hash {inspection.session_id_hash} · Invocation hash {inspection.invocation_id_hash}</p>
        <ul>{inspection.candidates.map((candidate, i) => <li key={i}>{candidate.path} · {candidate.operation_hint} hint · unverified</li>)}</ul>
        <ul>{inspection.omissions.map(note => <li key={note}>{note}</li>)}</ul><ul>{inspection.limitations.map(note => <li key={note}>{note}</li>)}</ul></section>}
    </details>
    {error && <p role="alert" className="notice error">{error}</p>}
  </section>;
}
