import { useEffect, useRef, useState } from 'react';
import { SearchPanel } from './SearchPanel';
import { ApiClient, ApiError, errorText, type Repository, type IndexStatus, type IndexedFilePage, type IndexedFile } from './api';

export function IndexPanel({ api, repository, onError }: { api: ApiClient; repository: Repository; onError: (error: unknown) => void }) {
  const [status, setStatus] = useState<IndexStatus | null>(null);
  const [files, setFiles] = useState<IndexedFilePage | null>(null);
  const [selected, setSelected] = useState<IndexedFile | null>(null);
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const alive = useRef(true);
  const attempt = useRef<string | null>(null);
  const retryKey = useRef<{ job: string; key: string } | null>(null);
  const detailRequest = useRef<AbortController | null>(null);
  const clearDialog = useRef<HTMLDialogElement>(null);
  const job = status?.latest_job;
  const pending = job?.status === 'queued' || job?.status === 'running';
  useEffect(() => { alive.current = true; return () => { alive.current = false; detailRequest.current?.abort(); }; }, []);
  useEffect(() => {
    const controller = new AbortController(); let timer: ReturnType<typeof setTimeout> | undefined;
    setLoading(true); setError('');
    async function load() {
      try {
        const [next, page] = await Promise.all([api.indexStatus(repository.id, controller.signal), api.indexFiles(repository.id, offset, controller.signal)]);
        if (controller.signal.aborted) return;
        setStatus(next);
        if ((next.result?.generation_id ?? null) !== page.generation_id) {
          setFiles(null); setSelected(null); timer = setTimeout(() => void load(), 250); return;
        }
        setFiles(page); setSelected(value => value?.generation_id === page.generation_id ? value : null);
        if (next.latest_job && ['queued', 'running'].includes(next.latest_job.status)) timer = setTimeout(() => void load(), 1000);
      } catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
      finally { if (!controller.signal.aborted) setLoading(false); }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [api, repository.id, offset, revision, onError]);

  async function mutate(action: () => Promise<unknown>) {
    setBusy(true); setError('');
    try { await action(); if (alive.current) setRevision(value => value + 1); }
    catch (failure) { if (alive.current) { setError(errorText(failure)); onError(failure); } }
    finally { if (alive.current) setBusy(false); }
  }
  async function start() {
    attempt.current ??= crypto.randomUUID();
    await api.startIndex(repository.id, attempt.current); attempt.current = null;
  }
  async function retry() {
    if (!job) return;
    if (retryKey.current?.job !== job.id) retryKey.current = { job: job.id, key: crypto.randomUUID() };
    await api.changeIndex(job.id, 'retry', retryKey.current.key); retryKey.current = null;
  }
  async function open(path: string) {
    detailRequest.current?.abort(); const controller = new AbortController(); detailRequest.current = controller;
    setSelected(null); setError('');
    try {
      const value = await api.indexFile(repository.id, path, controller.signal);
      if (controller.signal.aborted) return;
      if (value.generation_id !== files?.generation_id || value.repository_id !== repository.id) throw new ApiError('INDEX_CHANGED', 'Index generation changed. Refresh index status before opening metadata.');
      setSelected(value);
    } catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
  }
  return <section className="index-workspace" aria-labelledby="index-heading">
    <p className="eyebrow">Saved Python structure</p><h1 id="index-heading">{repository.name} index</h1><p className="repo-root">{repository.root}</p>
    <section className="panel index-overview"><h2>Refresh saved-file metadata</h2>
      <p>Index tracked saved Python files. Unchanged content is reused; source is parsed without executing it. Reviews remain available without an index.</p>
      <p className="footnote">Default bounds: 1,000 files, 512 KiB per file, 16 MiB total source and a 60-second deadline. Untracked files require explicit selection through the CLI/API.</p>
      <div className="actions"><button className="primary" disabled={busy || loading || pending} onClick={() => void mutate(start)}>Refresh Python index</button>
        <button disabled={busy} onClick={() => setRevision(value => value + 1)}>Refresh index status</button>
        <button disabled={busy || pending || (!status?.result && !job)} onClick={() => clearDialog.current?.showModal()}>Clear index data</button></div>
      {loading && <p role="status">Loading index metadata…</p>}
      {error && <p className="notice error" role="alert">{error}</p>}
      {job && <div className="index-job"><p>Latest index job: <code>{job.id}</code> · {job.status}{job.stage ? ` · ${job.stage}` : ''} · {job.processed_files} / {job.total_files} files processed</p>
        {pending && <button disabled={busy || job.cancel_requested} onClick={() => void mutate(() => api.changeIndex(job.id, 'cancel'))}>{job.cancel_requested ? 'Cancellation requested' : 'Cancel indexing'}</button>}
        {['failed', 'cancelled', 'interrupted'].includes(job.status) && <button disabled={busy} onClick={() => void mutate(retry)}>Retry index with current saved files</button>}
        {job.error_message && <p role="alert">{job.error_code}: {job.error_message}</p>}</div>}
      {status?.result ? <><p>{status.result.files_stored} stored files · {status.result.files_parsed} parsed · {status.result.files_reused} reused · {status.result.symbols} symbols</p>
        <p>{status.result.partial ? 'Partial generation: inspect file skips and limitations.' : 'Completed within the selected bounds.'}</p>
        <p className="footnote">Generation {status.result.generation_id} · indexed {status.indexed_at ? new Date(status.indexed_at).toLocaleString() : 'unavailable'}. Current file freshness has not been checked.</p>
        <details><summary>Index limitations</summary><ul>{status.result.limitations.map(value => <li key={value}>{value}</li>)}</ul></details></> : !loading && <p>No completed index yet. Start a refresh to extract Python structure.</p>}
    </section>
    <SearchPanel key={status?.result?.generation_id ?? "empty"} api={api} repositoryId={repository.id} onError={onError} />
    <div className="reviews-grid index-grid"><aside className="panel index-files" aria-label="Indexed files"><h2>Indexed files</h2>
      <nav aria-label="Indexed file metadata">{files?.items.map(file => <button key={file.path} onClick={() => void open(file.path)} aria-current={selected?.path === file.path ? 'true' : undefined}><strong>{file.path}</strong><span>{file.status} · {file.symbols_count} symbols</span></button>)}</nav>
      {files?.total === 0 && <p>No file metadata in this generation.</p>}
      <p>{files?.total ?? 0} files · page {Math.floor(offset / 20) + 1}</p>
      <div className="actions"><button disabled={loading || offset === 0} onClick={() => setOffset(value => Math.max(0, value - 20))}>Previous index files</button><button disabled={loading || !files || offset + files.items.length >= files.total} onClick={() => setOffset(value => value + 20)}>Next index files</button></div>
    </aside><section className="panel index-detail" aria-label="Python file metadata">{selected ? <>
      <h2>{selected.path}</h2><p>{selected.status} · {selected.line_count} lines · {selected.byte_count} bytes</p>
      <p className="footnote">Content hash {selected.content_hash ?? 'unavailable'} · {selected.extractor_version}. Metadata is historical; source is not stored here.</p>
      {selected.limitations.map(value => <p className="notice" key={value}>{value}</p>)}
      <h3>Functions and classes</h3>{selected.symbols.length ? <ul>{selected.symbols.map((symbol, i) => <li key={i}><strong>{symbol.qualified_name}</strong> · {symbol.kind} · lines {symbol.line_start}–{symbol.line_end}</li>)}</ul> : <p>No extracted definitions.</p>}
      <h3>Imports</h3><ul>{selected.imports.map((item, i) => <li key={i}>{'.'.repeat(item.level)}{item.module}{item.name ? ` · ${item.name}` : ''}{item.alias ? ` as ${item.alias}` : ''} · line {item.line_start}</li>)}</ul>
      <h3>Candidate calls</h3><p>These names are syntactic candidates, not resolved dependencies or a complete call graph.</p><ul>{selected.references.map((item, i) => <li key={i}>{item.name} · {item.scope ?? 'module scope'} · line {item.line}</li>)}</ul>
    </> : <><h2>Select an indexed file</h2><p>Inspect bounded definitions, imports, candidate call names and parse limitations.</p></>}</section></div>
    <dialog ref={clearDialog}><h2>Clear {repository.name} index data?</h2><p>This deletes this repository's saved index metadata and finished index jobs. Reviews, source and Git state are preserved. Independent backups may retain old metadata.</p><div className="actions"><button disabled={busy} onClick={() => clearDialog.current?.close()}>Cancel</button><button disabled={busy} onClick={() => void mutate(async () => { await api.clearIndex(repository.id); clearDialog.current?.close(); setSelected(null); setOffset(0); })}>Confirm clear index data</button></div></dialog>
  </section>;
}
