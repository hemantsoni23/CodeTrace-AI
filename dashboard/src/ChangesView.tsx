import { useEffect, useState } from 'react';
import { ApiClient, ApiError, errorText, type Changes, type Diff, type Repository, type RepositoryDetail, type Scope, type ReviewCreate } from './api';
import { DiffViewer } from './DiffViewer';

const scopes: { value: Scope; title: string; description: string }[] = [
  { value: 'unstaged', title: 'Unstaged', description: 'Index → saved working files. Unsaved buffers are excluded.' },
  { value: 'staged', title: 'Staged', description: 'HEAD → index. Saved edits after staging belong to Unstaged.' },
  { value: 'untracked', title: 'Untracked', description: 'Read one untracked file only when you select it.' },
];

export function ChangesView({ api, repository, onError, onRemove, onReview }: {
  api: ApiClient; repository: Repository; onError: (error: unknown) => void; onRemove: () => void;
  onReview?: (payload: ReviewCreate) => void;
}) {
  const [scope, setScope] = useState<Scope>('unstaged');
  const [revision, setRevision] = useState(0);
  const [detail, setDetail] = useState<RepositoryDetail | null>(null);
  const [changes, setChanges] = useState<Changes | null>(null);
  const [diff, setDiff] = useState<Diff | null>(null);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [diffLoading, setDiffLoading] = useState(false);
  const [error, setError] = useState('');
  const [diffError, setDiffError] = useState('');
  const [stale, setStale] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError(''); setDiff(null); setSelectedPath(null); setDiffLoading(false); setDiffError(''); setStale(false);
    void Promise.all([api.detail(repository.id, controller.signal), api.changes(repository.id, scope === 'untracked' ? 'unstaged' : scope, controller.signal)])
      .then(([repo, snapshot]) => {
        if (!controller.signal.aborted) { setDetail(repo); setChanges(snapshot); }
      }).catch(failure => {
        if (!controller.signal.aborted) { setChanges(null); setDetail(null); setError(errorText(failure)); onError(failure); }
      }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [api, repository.id, scope, revision, onError]);

  useEffect(() => {
    if (selectedPath === null || !changes || loading) return;
    const controller = new AbortController();
    setDiffLoading(true); setDiff(null); setDiffError('');
    void api.diff(repository.id, scope, scope === 'untracked' ? null : changes.snapshot_hash,
      scope === 'untracked' ? selectedPath : undefined, controller.signal)
      .then(snapshot => { if (!controller.signal.aborted) setDiff(snapshot); })
      .catch(failure => {
        if (controller.signal.aborted) return;
        setDiffError(errorText(failure));
        if (failure instanceof ApiError && failure.code === 'SNAPSHOT_CHANGED') setStale(true);
        onError(failure);
      }).finally(() => { if (!controller.signal.aborted) setDiffLoading(false); });
    return () => controller.abort();
  }, [api, repository.id, scope, changes, selectedPath, loading, onError]);

  function changeScope(next: Scope) {
    setChanges(null); setDiff(null); setSelectedPath(null); setScope(next);
  }

  const selectedFile = diff?.files.find(file => file.path === selectedPath);
  const description = scopes.find(item => item.value === scope)!.description;
  const files = scope === 'untracked' ? changes?.untracked.map(filePath => ({ path: filePath, skip_reason: null, additions: null, deletions: null })) : changes?.files;

  return <section className="workspace" aria-labelledby="workspace-heading">
    <div className="workspace-heading"><div><p className="eyebrow">Saved changes</p>
      <h1 id="workspace-heading">{repository.name}</h1><p className="repo-root">{repository.root}</p></div>
      <div className="actions"><button onClick={() => setRevision(value => value + 1)} disabled={loading}>Refresh changes</button>
        <button className="quiet danger" onClick={onRemove}>Remove registration</button></div></div>
    <div className="repo-meta"><span className="branch">Branch · {detail?.branch ?? 'Unavailable'}</span>
      <span>{detail?.head ? `HEAD ${detail.head.slice(0, 10)}` : detail ? 'No initial commit' : 'Checking repository…'}</span></div>
    <div className="scope-buttons" role="group" aria-label="Snapshot scope">
      {scopes.map(item => <button key={item.value} aria-pressed={scope === item.value} onClick={() => changeScope(item.value)}>{item.title}</button>)}
    </div>
    <p className="scope-description">{description}</p>
    {onReview && <button className="primary" disabled={loading || stale || !changes || (scope === 'untracked' && (!selectedFile || !!selectedFile.skip_reason || diffLoading))}
      onClick={() => onReview({ provider: 'deterministic', repository_id: repository.id, scope, paths: scope === 'untracked' ? [selectedPath!] : [], snapshot_hash: scope === 'untracked' ? diff!.snapshot_hash : changes!.snapshot_hash })}>
      Review {scope === 'untracked' ? 'selected untracked file' : `${scope} snapshot`}</button>}
    {error && <div className="notice error" role="alert">{error}</div>}
    {stale && <div className="notice warning" role="alert">Saved scope changed. Refresh changes before opening another diff.</div>}
    {loading && <p role="status" className="notice">Collecting saved changes…</p>}
    {changes && !loading && <>
      <div className="snapshot-meta"><span>{scope === 'untracked' ? `${changes.untracked.length} candidates` : `${changes.files.length} files`}</span>
        {scope !== 'untracked' && <span title={changes.snapshot_hash}>Snapshot {changes.snapshot_hash.slice(0, 12)}</span>}
        <span>Collected {new Date(changes.captured_at).toLocaleTimeString()}</span></div>
      <div className="inspection panel">
        <nav className="file-list" aria-label="Changed files">
          {files?.map(file => <button key={file.path} className={selectedPath === file.path ? 'selected' : ''}
            aria-current={selectedPath === file.path ? 'true' : undefined} disabled={stale}
            onClick={() => setSelectedPath(file.path)}>
            <span className="file-name">{file.path}</span>
            {file.skip_reason ? <span className="skip">{file.skip_reason}</span> : file.additions !== null && <span className="counts">+{file.additions} / −{file.deletions}</span>}
          </button>)}
          {!files?.length && <p className="empty">{scope === 'untracked' ? 'No untracked candidates.' : 'No changes in this scope.'}</p>}
        </nav>
        <div className="diff-pane" aria-busy={diffLoading}>
          {diffLoading && <p role="status" className="empty">Loading snapshot diff…</p>}
          {diffError && <p className="notice error" role="alert">{diffError}</p>}
          {selectedFile && !diffLoading && <DiffViewer file={selectedFile} />}
          {!selectedPath && <div className="diff-placeholder"><span className="code-glyph">{'{ }'}</span>
            <h2>Select a changed file</h2><p>Inspect old and new lines from the saved snapshot.</p></div>}
          {diff && selectedPath && !selectedFile && <p className="notice warning" role="alert">This file is no longer in the selected snapshot. Refresh changes.</p>}
        </div>
      </div>
      {[...new Set([...changes.limitations, ...(diff?.limitations ?? [])])].length > 0 && <aside className="notice" aria-label="Snapshot limitations">
        <h3>Collection notes</h3><ul>{[...new Set([...changes.limitations, ...(diff?.limitations ?? [])])].map(note => <li key={note}>{note}</li>)}</ul>
      </aside>}
      <details className="settings"><summary>Repository settings and limits</summary>
        <p>{changes.limits.max_files} files · {changes.limits.max_file_bytes.toLocaleString()} bytes per file · {changes.limits.max_context_bytes.toLocaleString()} context bytes</p>
        <p>Additional exclusions: {repository.exclusions.length ? repository.exclusions.join(', ') : 'None'}. Default exclusions remain active.</p>
        <p>To change these settings, remove this registration and register it again.</p>
      </details>
    </>}
    <p className="footnote">Source is shown as text and held in memory. Inspection does not run repository code or modify Git state.</p>
  </section>;
}
