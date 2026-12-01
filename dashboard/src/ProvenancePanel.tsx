import { AdapterPanel } from './AdapterPanel';
import { useEffect, useRef, useState } from 'react';
import { ApiClient, errorText, type LabelPage, type ProvenanceFile, type ProvenanceReport, type Repository, type ReviewJob, type Scope, type SourceLabel } from './api';

export function SourceLabelEvidence({ file }: { file: ProvenanceFile }) {
  return <section aria-label={`Source labels for ${file.path}`} className="source-label-evidence">
    <p><strong className="badge">{file.source_attribution}</strong> · {file.status} · changed after-side lines only</p>
    <details><summary>Source evidence · {file.path}</summary>
      <p className="footnote">Content hash {file.content_hash ?? 'unavailable'}. File-change labels describe selected changes, not every character in the file.</p>
      {!file.labels.length && <p>No user label matches this exact snapshot.</p>}
      {file.ranges.map((range, i) => <p key={i}>Lines {range.start}–{range.end}: {range.source_attribution} · {range.status}</p>)}
      {file.labels.map(label => <p key={label.id}>User label {label.id}: {label.label} · {label.range ? `lines ${label.range.start}–${label.range.end}` : 'file change'} · {new Date(label.created_at).toLocaleString()}</p>)}
      {file.events.map(item => <details key={item.event.event_id}><summary>{item.origin} event · {item.mapping_status}</summary><p>Agent: {item.event.agent_name ?? 'unknown'} · Model: {item.event.model_name ?? 'unknown'}</p><pre className="source-excerpt">{JSON.stringify(item, null, 2)}</pre></details>)}
      {file.limitations.map(note => <p key={note}>{note}</p>)}
    </details>
  </section>;
}

export function ReviewSourceLabels({ api, job, path, onError }: { api: ApiClient; job: ReviewJob; path: string; onError: (error: unknown) => void }) {
  const [file, setFile] = useState<ProvenanceFile | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => { setFile(null); setError(''); return () => request.current?.abort(); }, [job.id, path]);
  async function inspect() {
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setBusy(true); setFile(null); setError('');
    try { const value = await api.provenance(job.repository_id, job.scope, job.paths, job.snapshot_hash, controller.signal); if (!controller.signal.aborted) setFile(value.files.find(item => item.path === path) ?? null); }
    catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <div><button disabled={busy} onClick={() => void inspect()}>Inspect source labels · {path}</button>
    <p className="footnote">Snapshot labels are separate from the original finding and reviewing model.</p>
    {error && <p role="alert">{error} Historical labels remain in Provenance.</p>}{file && <SourceLabelEvidence file={file} />}</div>;
}

export function ProvenancePanel({ api, repository, onError }: { api: ApiClient; repository: Repository; onError: (error: unknown) => void }) {
  const [scope, setScope] = useState<Scope>('unstaged'), [paths, setPaths] = useState<string[]>([]), [untracked, setUntracked] = useState<string[]>([]);
  const [report, setReport] = useState<ProvenanceReport | null>(null), [history, setHistory] = useState<LabelPage | null>(null);
  const [filePath, setFilePath] = useState(''), [rangeIndex, setRangeIndex] = useState('file');
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [revision, setRevision] = useState(0), [offset, setOffset] = useState(0), [remove, setRemove] = useState<SourceLabel | null>(null);
  const mutation = useRef<AbortController | null>(null);
  const selection = paths.join('\0');
  useEffect(() => () => mutation.current?.abort(), []);
  useEffect(() => {
    const controller = new AbortController(); setReport(null); setError(''); setFilePath(''); setRangeIndex('file');
    if (scope === 'untracked' && !paths.length) {
      void api.changes(repository.id, scope, controller.signal).then(value => { if (!controller.signal.aborted) setUntracked(value.untracked); }).catch(failure => { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } });
      return () => controller.abort();
    }
    void api.provenance(repository.id, scope, paths, null, controller.signal).then(value => { if (!controller.signal.aborted) { setReport(value); setFilePath(value.files.find(file => file.labelable)?.path ?? ''); } }).catch(failure => { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } });
    return () => controller.abort();
  }, [api, repository.id, scope, selection, revision, onError]);
  useEffect(() => {
    const controller = new AbortController();
    void api.sourceLabels(repository.id, offset, controller.signal).then(value => { if (!controller.signal.aborted) setHistory(value); }).catch(failure => { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } });
    return () => controller.abort();
  }, [api, repository.id, offset, revision, onError]);
  async function write(label?: 'user_labelled_human' | 'user_labelled_ai') {
    const controller = new AbortController(); mutation.current = controller; setBusy(true); setError('');
    try {
      if (label && report) {
        const file = report.files.find(value => value.path === filePath); if (!file?.labelable) return;
        const range = rangeIndex === 'file' ? null : file.ranges[Number(rangeIndex)];
        await api.labelSource({ repository_id: repository.id, scope: report.scope, paths: report.paths, snapshot_hash: report.snapshot_hash, path: file.path, label, range: range ? { start: range.start, end: range.end } : null }, controller.signal);
      } else if (remove) await api.deleteSourceLabel(remove.id, controller.signal);
      if (!controller.signal.aborted) { setRemove(null); setOffset(0); setRevision(value => value + 1); }
    } catch (failure) { if (!controller.signal.aborted) { setReport(null); setError(errorText(failure)); onError(failure); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  const selected = report?.files.find(file => file.path === filePath);
  return <section className="repository-page" aria-labelledby="provenance-heading"><p className="eyebrow">Source evidence</p><h1 id="provenance-heading">{repository.name}</h1>
    <section className="panel"><h2>Snapshot source labels</h2><p>User labels are self-reports. Unknown means no reliable attribution; it does not mean human or AI.</p><p>No agent adapter is supported or enabled. Reviewing model identity is separate from code source.</p>
      <fieldset disabled={busy}><label>Provenance scope<select value={scope} onChange={event => { setScope(event.target.value as Scope); setPaths([]); }}><option value="unstaged">Unstaged</option><option value="staged">Staged</option><option value="untracked">Selected untracked files</option></select></label>
        {scope === 'untracked' && <div><p>Select 1–20 untracked files.</p>{untracked.map(path => <label key={path}><input type="checkbox" checked={paths.includes(path)} disabled={!paths.includes(path) && paths.length >= 20} onChange={event => setPaths(value => event.target.checked ? [...value, path] : value.filter(item => item !== path))} />{path}</label>)}</div>}
        <button onClick={() => setRevision(value => value + 1)}>Refresh source labels</button>
        {report && <><p>Snapshot {report.snapshot_hash} · matched when captured; later changes require refresh.</p>
          {!report.files.length && <p>No collected changes in this scope.</p>}
          <label>Change to label<select value={filePath} onChange={event => { setFilePath(event.target.value); setRangeIndex('file'); }}><option value="">Choose a labelable Python change</option>{report.files.filter(file => file.labelable).map(file => <option key={file.path} value={file.path}>{file.path}</option>)}</select></label>
          {selected && <label>Label target<select value={rangeIndex} onChange={event => setRangeIndex(event.target.value)}><option value="file">All changed after-side lines in this file</option>{selected.ranges.map((range, i) => range.end - range.start < 1000 && <option key={i} value={String(i)}>Changed lines {range.start}–{range.end}</option>)}</select></label>}
          <div className="actions"><button disabled={!selected?.labelable} onClick={() => void write('user_labelled_human')}>Label as human</button><button disabled={!selected?.labelable} onClick={() => void write('user_labelled_ai')}>Label as AI-assisted</button></div></>}
      </fieldset>{error && <p role="alert" className="notice error">{error}</p>}
      {report?.files.map(file => <article className="finding" key={file.path}><h3>{file.path}</h3><SourceLabelEvidence file={file} /></article>)}
      <details><summary>Matching limits</summary><ul>{report?.limitations.map(note => <li key={note}>{note}</li>)}</ul><p>Returning to an identical fingerprint can show its historical labels again. This does not establish an edit history. No authorship percentages are computed.</p></details>
    </section>
    <AdapterPanel api={api} repository={repository} onError={onError} />
    <section className="panel"><h2>Saved labels</h2><p>Historical metadata across snapshots. Review retention and index clearing do not delete labels. Backups remain independent.</p>
      {history?.items.map(label => <article className="finding" key={label.id}><p>{label.path} · {label.scope} · {label.label} · {label.range ? `${label.range.start}–${label.range.end}` : 'file change'}</p><p className="footnote">{label.id} · {label.snapshot_hash}</p><button disabled={busy} onClick={() => setRemove(label)}>Remove label · {label.id.slice(0, 8)}</button></article>)}
      {history && <p>{history.total} saved label(s).</p>}<div className="actions"><button disabled={busy || offset === 0} onClick={() => setOffset(value => Math.max(0, value - 20))}>Previous source labels</button><button disabled={busy || !history || offset + history.items.length >= history.total} onClick={() => setOffset(value => value + 20)}>Next source labels</button></div>
      {remove && <div role="alertdialog" aria-label="Remove source label"><p>Delete label {remove.id} for {remove.path}? Source, Git and original review results stay intact; backups may retain this label.</p><button disabled={busy} onClick={() => setRemove(null)}>Cancel label removal</button><button disabled={busy} onClick={() => void write()}>Confirm label removal</button></div>}
    </section>
  </section>;
}
