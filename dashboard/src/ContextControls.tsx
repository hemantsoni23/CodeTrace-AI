import { useEffect, useRef, useState } from 'react';
import { ApiClient, errorText, type ContextOptions, type ContextPreview, type ContextSelection, type IndexedSource, type Scope } from './api';
import { SourceExcerpt } from './SearchPanel';

export function ContextSummary({ api, repositoryId, selection, stale, onError }: { api: ApiClient; repositoryId: string; selection: ContextSelection; stale?: boolean | null; onError?: (error: unknown) => void }) {
  const [source, setSource] = useState<IndexedSource | null>(null), [error, setError] = useState('');
  const request = useRef<AbortController | null>(null);
  useEffect(() => { setSource(null); setError(''); return () => request.current?.abort(); }, [selection, repositoryId]);
  async function open(item: NonNullable<ContextSelection['items']>[number]) {
    if (!item.generation_id) return;
    request.current?.abort(); const controller = new AbortController(); request.current = controller; setSource(null); setError('');
    try { const value = await api.indexedSource(repositoryId, item.generation_id, item.path, item.content_hash, item.line_start, Math.min(item.line_end, item.line_start + 79), controller.signal); if (!controller.signal.aborted) setSource(value); }
    catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError?.(failure); } }
  }
  return <div className="context-summary"><p>Context requested: {selection.requested} · effective: {selection.effective} · {selection.input_bytes} bytes · {selection.related_files ?? 0} related file(s).</p>
    {!!selection.related_files && <p>{stale === true ? 'Related source changed after collection; this metadata records the original hashes.' : stale === false ? 'Related source matched when checked at completion; later edits require another check.' : 'Related source freshness after collection is unknown.'}</p>}
    <details><summary>Selected context and reasons</summary><ul>{selection.items?.map((item, i) => <li key={i}><strong>{item.path}:{item.line_start}–{item.line_end}</strong> · {item.role} · {item.source_scope}{item.truncated ? ' · truncated' : ''}<p>{item.reasons.join(' ')}</p><p className="footnote">Hash {item.content_hash}</p>{item.role === 'related_candidate' && item.generation_id && <button type="button" onClick={() => void open(item)}>Inspect checked related source · {item.path}</button>}</li>)}</ul>
      {!!selection.skipped?.length && <><h4>Omitted context</h4><ul>{selection.skipped.map((item, i) => <li key={i}>{item.path}: {item.reason}</li>)}</ul></>}
      <ul>{selection.limitations?.map(value => <li key={value}>{value}</li>)}</ul></details>
    {error && <p role="alert" className="notice error">{error}</p>}{source && <SourceExcerpt source={source} />}</div>;
}

function numberedFiles(input: Record<string, unknown>) {
  const values = [...(Array.isArray(input.files) ? input.files : []), ...(Array.isArray(input.related) ? input.related : [])];
  return values.filter(value => value && typeof value.path === 'string').map(value => ({ path: value.path as string, lines: (Array.isArray(value.after) ? value.after : Array.isArray(value.lines) ? value.lines : []).filter((line: {line?:unknown;text?:unknown}) => Number.isSafeInteger(line.line) && typeof line.text === 'string') as {line:number;text:string}[] }));
}

export function ContextControls({ api, repositoryId, scope, paths, snapshotHash, options, onOptions, budget, disabled, onError }: {
  api: ApiClient; repositoryId: string; scope: Scope; paths: string[]; snapshotHash: string | null; options: ContextOptions;
  onOptions: (options: ContextOptions) => void; budget: number; disabled: boolean; onError: (error: unknown) => void;
}) {
  const [preview, setPreview] = useState<ContextPreview | null>(null), [error, setError] = useState(''), [loading, setLoading] = useState(false);
  const request = useRef<AbortController | null>(null);
  const key = JSON.stringify({ repositoryId, scope, paths, snapshotHash, options, budget });
  useEffect(() => { request.current?.abort(); setPreview(null); setError(''); setLoading(false); return () => request.current?.abort(); }, [key]);
  async function inspect() {
    request.current?.abort(); const controller = new AbortController(); request.current = controller; setLoading(true); setError(''); setPreview(null);
    try { const value = await api.previewContext(repositoryId, { scope, paths: scope === 'untracked' ? paths : [], snapshot_hash: snapshotHash, context: options, max_bytes: budget }, controller.signal); if (!controller.signal.aborted) setPreview(value); }
    catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
    finally { if (!controller.signal.aborted) setLoading(false); }
  }
  return <fieldset className="model-controls" disabled={disabled}><legend>Review context</legend>
    <label>Context mode<select value={options.mode ?? 'diff_only'} onChange={event => onOptions({ ...options, mode: event.target.value as ContextOptions['mode'] })}><option value="diff_only">Diff only</option><option value="diff_ast">Diff and enclosing Python structure</option><option value="related">Diff, Python structure and related candidates</option></select></label>
    {options.mode === 'related' && <label>Maximum related files<input type="number" min={1} max={5} value={options.max_related_files ?? 3} onChange={event => onOptions({ ...options, max_related_files: Number(event.target.value) })} /></label>}
    <p className="footnote">Expansion applies to local-model reviews; offline PY001 is unchanged. Preview works without a model. Related excerpts use tracked saved files and cannot become finding locations. Current preview budget: {budget} bytes.</p>
    <button type="button" disabled={loading || (scope === 'untracked' && !paths.length)} onClick={() => void inspect()}>{loading ? 'Collecting context…' : 'Preview review context'}</button>
    {error && <p role="alert" className="notice error">{error}</p>}
    {preview && <section aria-label="Review context preview"><p>Preview snapshot {preview.snapshot_hash.slice(0, 12)}. Submission collects inputs again; preview source is not stored with the job.</p>
      <ContextSummary api={api} repositoryId={repositoryId} selection={preview.selection} onError={onError} />
      <details><summary>Supplied source excerpts</summary>{numberedFiles(preview.model_input).map((file, i) => <div key={i}><h4>{file.path}</h4><pre className="source-excerpt"><code>{file.lines.map(line => `${line.line}  ${line.text}`).join('\n')}</code></pre></div>)}</details></section>}
  </fieldset>;
}
