import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiClient, ApiError, errorText, type LocalModelOptions, type DiffFile, type Finding, type JobSummary, type Repository, type ReviewCreate, type ReviewJob, type Scope } from './api';
import { ModelControls } from './ModelControls';
import { ContextControls, ContextSummary } from './ContextControls';
import { FindingCards } from './FindingCards';
import { HistoryData } from './HistoryData';
import { DiffViewer } from './DiffViewer';
import { ComparisonPanel } from './ComparisonPanel';
import { evidenceFile, pending, retryable } from './reviews';

export function ReviewWorkspace({ api, repository, draft, jobId, onOpenJob, onError, onDeleted }: {
  api: ApiClient; repository: Repository; draft: ReviewCreate | null; jobId: string | null;
  onDeleted?: () => void; onOpenJob: (id: string) => void; onError: (error: unknown) => void;
}) {
  const initial = draft?.repository_id === repository.id ? draft : null;
  const [provider, setProvider] = useState<'deterministic' | 'local_model'>('deterministic');
  const [contextOptions, setContextOptions] = useState<import('./api').ContextOptions>({ mode: 'diff_only', max_related_files: 3 });
  const [modelOptions, setModelOptions] = useState<LocalModelOptions | null>(null);
  const [scope, setScope] = useState<Scope>(initial?.scope ?? 'unstaged');
  const [paths, setPaths] = useState<string[]>(initial?.paths ?? []);
  const [expectedHash, setExpectedHash] = useState<string | null>(initial?.snapshot_hash ?? null);
  const [candidates, setCandidates] = useState<string[]>([]);
  const [filters, setFilters] = useState({ status: '', scope: '', created_from: '', created_before: '' });
  const [offset, setOffset] = useState(0);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [job, setJob] = useState<ReviewJob | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [historyRevision, setHistoryRevision] = useState(0);
  const [jobRefresh, setJobRefresh] = useState(0);
  const [listError, setListError] = useState('');
  const [jobError, setJobError] = useState('');
  const [actionError, setActionError] = useState('');
  const [busy, setBusy] = useState(false);
  const [listLoading, setListLoading] = useState(true);
  const [jobLoading, setJobLoading] = useState(false);
  const [evidence, setEvidence] = useState<{ file: DiffFile; finding: Finding } | null>(null);
  const [evidenceError, setEvidenceError] = useState('');
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const retryKey = useRef<{ id: string; key: string } | null>(null);
  const actions = useRef<AbortController | null>(null);
  const evidenceRequest = useRef<AbortController | null>(null);

  useEffect(() => () => { actions.current?.abort(); evidenceRequest.current?.abort(); }, []);

  useEffect(() => {
    const controller = new AbortController();
    setListLoading(true); setListError(''); setJobs([]); setTotal(0);
    void api.jobs(repository.id, controller.signal, { ...filters, offset }).then(page => {
      if (!controller.signal.aborted) { setJobs(page.items); setTotal(page.total); if (offset > 0 && offset >= page.total) setOffset(0); }
    }).catch(error => {
      if (!controller.signal.aborted) { setListError(errorText(error)); onError(error); }
    }).finally(() => { if (!controller.signal.aborted) setListLoading(false); });
    return () => controller.abort();
  }, [api, repository.id, refresh, onError, filters, offset]);

  useEffect(() => {
    const controller = new AbortController();
    setCandidates([]);
    if (scope === 'untracked') void api.changes(repository.id, 'unstaged', controller.signal).then(snapshot => {
      if (!controller.signal.aborted) setCandidates(snapshot.untracked);
    }).catch(error => { if (!controller.signal.aborted) { setActionError(errorText(error)); onError(error); } });
    return () => controller.abort();
  }, [api, repository.id, scope, onError]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    setJob(null); setJobError(''); setEvidence(null); setEvidenceError(''); setEvidenceLoading(false);
    evidenceRequest.current?.abort();
    if (!jobId) { setJobLoading(false); return () => controller.abort(); }
    setJobLoading(true);
    async function poll() {
      try {
        const value = await api.job(jobId!, controller.signal);
        if (controller.signal.aborted) return;
        if (value.repository_id !== repository.id) throw new ApiError('REPOSITORY_MISMATCH', 'This review belongs to another repository. Open it from its repository workspace.');
        setJob(value); setJobLoading(false); setJobError('');
        if (pending(value)) timer = setTimeout(() => void poll(), 1_000);
        else setRefresh(value => value + 1);
      } catch (error) {
        if (!controller.signal.aborted) {
          setJobError(errorText(error)); setJobLoading(false); setJob(null); setEvidence(null); onError(error);
        }
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [api, repository.id, jobId, jobRefresh, onError]);

  function selectScope(value: Scope) {
    setScope(value); setPaths([]); setExpectedHash(null); attempt.current = null; setActionError('');
  }

  async function start(event: FormEvent) {
    event.preventDefault();
    const payload: ReviewCreate = { provider, ...(provider === 'local_model' ? { local_model: modelOptions, context: contextOptions } : {}), repository_id: repository.id, scope, paths: scope === 'untracked' ? [...paths].sort() : [], snapshot_hash: expectedHash };
    if (provider === 'local_model' && !modelOptions) return;
    const body = JSON.stringify(payload);
    if (!attempt.current || attempt.current.body !== body) attempt.current = { body, key: crypto.randomUUID() };
    const controller = new AbortController(); actions.current = controller;
    setBusy(true); setActionError('');
    try {
      const created = await api.startReview(payload, attempt.current.key, controller.signal);
      if (controller.signal.aborted) return;
      attempt.current = null; setRefresh(value => value + 1); onOpenJob(created.id);
    } catch (error) { if (!controller.signal.aborted) { setActionError(errorText(error)); onError(error); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }

  async function mutate(action: 'cancel' | 'retry') {
    if (!job) return;
    const controller = new AbortController(); actions.current = controller;
    setBusy(true); setActionError('');
    try {
      if (action === 'retry' && retryKey.current?.id !== job.id) retryKey.current = { id: job.id, key: crypto.randomUUID() };
      const value = action === 'cancel' ? await api.cancelReview(job.id, controller.signal)
        : await api.retryReview(job.id, retryKey.current!.key, controller.signal);
      if (controller.signal.aborted) return;
      if (action === 'retry') { retryKey.current = null; onOpenJob(value.id); }
      setJobRefresh(value => value + 1); setRefresh(value => value + 1);
    } catch (error) { if (!controller.signal.aborted) { setActionError(errorText(error)); onError(error); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }

  async function openEvidence(finding: Finding) {
    if (!job) return;
    evidenceRequest.current?.abort();
    const controller = new AbortController(); evidenceRequest.current = controller;
    setEvidence(null); setEvidenceError(''); setEvidenceLoading(true);
    try {
      const diff = await api.reviewEvidence(job, controller.signal);
      if (!controller.signal.aborted) setEvidence({ file: evidenceFile(job, finding, diff), finding });
    } catch (error) {
      if (!controller.signal.aborted) { setEvidenceError(error instanceof ApiError && error.code === 'SNAPSHOT_CHANGED'
        ? 'Evidence is stale: saved inputs changed. The finding remains attached to its original snapshot; start a new review for current code.' : errorText(error)); onError(error); }
    } finally { if (!controller.signal.aborted) setEvidenceLoading(false); }
  }

  return <section className="reviews-workspace" aria-labelledby="reviews-heading">
    <p className="eyebrow">Saved-change review</p><h1 id="reviews-heading">{repository.name}</h1><p className="repo-root">{repository.root}</p>
    <form className="panel review-form" onSubmit={start}>
      <div><h2>Review saved changes</h2><p>Choose the offline PY001 check or explicitly selected local-model suggestions. Repository code is never executed.</p></div>
      <label>Review provider<select value={provider} disabled={busy} onChange={event => { setProvider(event.target.value as typeof provider); setModelOptions(null); attempt.current = null; }}>
        <option value="deterministic">Deterministic · offline PY001</option><option value="local_model">Local model · explicit installed model</option>
      </select></label>
      {provider === 'local_model' && <ModelControls api={api} onOptions={setModelOptions} onError={onError} disabled={busy} />}
      <label>Review scope<select value={scope} disabled={busy} onChange={event => selectScope(event.target.value as Scope)}>
        <option value="unstaged">Unstaged · index to saved files</option><option value="staged">Staged · HEAD to index</option><option value="untracked">Explicit untracked files</option>
      </select></label>
      {scope === 'untracked' && <fieldset disabled={busy} className="untracked-selection"><legend>Select up to 20 untracked files</legend>
        {candidates.map(file => <label className="check" key={file}><input type="checkbox" checked={paths.includes(file)}
          disabled={!paths.includes(file) && paths.length >= 20} onChange={event => { setPaths(value => event.target.checked ? [...value, file] : value.filter(path => path !== file)); setExpectedHash(null); }} />{file}</label>)}
        {!candidates.length && <p className="muted">No untracked candidates loaded.</p>}
      </fieldset>}
      {expectedHash && <p className="snapshot-meta">Using inspected snapshot {expectedHash.slice(0, 12)}. <button type="button" className="quiet" disabled={busy} onClick={() => { setExpectedHash(null); attempt.current = null; }}>Use current saved inputs</button></p>}
      <ContextControls api={api} repositoryId={repository.id} scope={scope} paths={paths} snapshotHash={expectedHash} options={contextOptions} onOptions={setContextOptions} budget={modelOptions?.max_context_bytes ?? 8192} disabled={busy} onError={onError} />
      <button className="primary" disabled={busy || (scope === 'untracked' && !paths.length) || (provider === 'local_model' && !modelOptions)}>{busy ? 'Submitting action…' : provider === 'local_model' ? 'Start local-model review' : 'Start deterministic review'}</button>
      <p className="footnote">Staged and unstaged are separate reviews. Unsaved buffers are excluded. Jobs continue if you leave this page.</p>
    </form>
    {actionError && <p role="alert" className="notice error">{actionError} If a submission response was lost, refresh recent reviews before starting another.</p>}
    <div className="reviews-grid">
      <aside className="panel recent-reviews" aria-label="Recent reviews">
        <div className="section-heading"><h2>Review history</h2><button disabled={listLoading} onClick={() => { setRefresh(value => value + 1); setHistoryRevision(value => value + 1); }}>Refresh reviews</button></div>
        <form className="history-filters" onSubmit={event => {
          event.preventDefault(); const data = new FormData(event.currentTarget);
          setOffset(0); setFilters({ status: String(data.get('status')), scope: String(data.get('scope')),
            created_from: data.get('from') ? new Date(String(data.get('from'))).toISOString() : '',
            created_before: data.get('before') ? new Date(String(data.get('before'))).toISOString() : '' });
        }}>
          <label>History status<select name="status"><option value="">All statuses</option>{['queued','running','completed','failed','cancelled','interrupted'].map(value => <option key={value}>{value}</option>)}</select></label>
          <label>History scope<select name="scope"><option value="">All scopes</option>{['staged','unstaged','untracked'].map(value => <option key={value}>{value}</option>)}</select></label>
          <label>Created from<input type="datetime-local" name="from" /></label><label>Created before<input type="datetime-local" name="before" /></label>
          <button disabled={listLoading}>Apply history filters</button>
        </form>
        {listLoading && <p role="status">Loading reviews…</p>}
        {listError && <p className="notice error" role="alert">{listError}</p>}
        <nav aria-label="Review jobs">{jobs.map(item => <button key={item.id} className={`review-job ${jobId === item.id ? 'selected' : ''}`} onClick={() => onOpenJob(item.id)}>
          <span className={`job-status ${item.status}`}>{item.status}</span><strong>{item.scope}</strong><small>{item.id}</small>
          <small>{item.stage ?? new Date(item.created_at).toLocaleString()}</small>
        </button>)}</nav>
        {!listLoading && !jobs.length && !listError && <p className="empty">{Object.values(filters).some(Boolean) ? 'No reviews match these filters.' : 'No reviews yet. Start a saved-change review above.'}</p>}
        <p className="footnote">{total} matching review(s) · page {Math.floor(offset / 20) + 1}. Newest first; refresh after other clients change history.</p>
        <div className="actions"><button disabled={listLoading || offset === 0} onClick={() => setOffset(value => Math.max(0, value - 20))}>Previous reviews</button>
          <button disabled={listLoading || offset + 20 >= total} onClick={() => setOffset(value => value + 20)}>Next reviews</button></div>
        <form onSubmit={event => { event.preventDefault(); const data = new FormData(event.currentTarget); onOpenJob(String(data.get('jobId')).trim()); }}>
          <label>Open review by ID<input name="jobId" required pattern="[0-9a-fA-F-]{36}" placeholder="Review UUID" /></label><button>Open review</button>
        </form>
      </aside>
      <section className="panel review-detail" aria-label="Review detail" aria-busy={jobLoading}>
        {jobLoading && <p role="status">Loading review…</p>}
        {jobError && <p role="alert" className="notice error">{jobError} <button onClick={() => setJobRefresh(value => value + 1)}>Retry job status</button></p>}
        {!jobId && <div className="diff-placeholder"><h2>Select a review</h2><p>Open a persisted run to inspect status, findings, and evidence.</p></div>}
        {job && <>
          <div className="section-heading"><div><p className="eyebrow">{job.kind} · {job.scope}</p><h2>Review {job.id.slice(0, 8)}</h2></div><span className={`job-status ${job.status}`}>{job.status}</span></div>
          <p className="review-id">Job ID <code>{job.id}</code></p>
          <p className="footnote">Created {new Date(job.created_at).toLocaleString()}{job.started_at && job.finished_at
            ? ` · Duration ${Math.max(0, (Date.parse(job.finished_at) - Date.parse(job.started_at)) / 1000).toFixed(2)} s` : ''}</p>
          <p role="status">{pending(job) ? `${job.stage ?? 'Waiting for worker'}${job.cancel_requested ? ' · cancellation requested' : ''}` : `Finished ${new Date(job.finished_at ?? job.created_at).toLocaleString()}`}</p>
          <div className="actions"><button disabled={busy || jobLoading} onClick={() => setJobRefresh(value => value + 1)}>Refresh selected review</button>{pending(job) && <button disabled={busy || job.cancel_requested} onClick={() => void mutate('cancel')}>Cancel review</button>}
            {retryable(job) && <button disabled={busy} onClick={() => void mutate('retry')}>Retry with current saved inputs</button>}
            <a href={`#review=${job.id}`}>Link to this review</a></div>
          {job.retry_of && <p className="footnote">Retry of <a href={`#review=${job.retry_of}`}>{job.retry_of}</a>. This run captured fresh saved inputs.</p>}
          {job.error_code && <p role="alert" className="notice error">{job.error_code}: {job.error_message}</p>}
          {job.result && <>
            <p className="review-summary">{job.result.summary}</p>
            <p className="muted">{job.result.files_analyzed} / {job.result.files_considered} files checked · {job.result.checks_run} checks · {(job.result.findings ?? []).length} {job.result.provider === 'deterministic' ? 'warnings' : 'findings'}</p>
            <p className="snapshot-meta" title={job.snapshot_hash}>Snapshot {job.snapshot_hash.slice(0, 12)} · Provider: {job.result.provider}</p>
            {job.result.provider !== 'deterministic' && <p className="notice">Model: {job.result.model ?? 'unavailable'} · runtime {job.result.runtime_version ?? 'unavailable'} · {job.result.context_scope} context, {job.result.context_bytes} bytes · {job.result.attempts} attempt(s), {job.result.latency_ms} ms. Runtime-reported prompt/output tokens: {job.result.prompt_tokens ?? 'unavailable'} / {job.result.completion_tokens ?? 'unavailable'}. Model suggestion text may quote source and is retained in history.</p>}
            <p className={`notice ${job.result.stale_at_completion ? 'warning' : ''}`}>{job.result.stale_at_completion === true ? 'Inputs had changed by completion.' : job.result.stale_at_completion === false ? 'Inputs matched at completion; opening evidence checks again.' : 'Finish-time freshness is unknown; opening evidence checks current inputs.'}</p>
            {job.result.context_selection && <ContextSummary api={api} repositoryId={repository.id} selection={job.result.context_selection} stale={job.result.context_stale_at_completion} onError={onError} />}
            <FindingCards key={`${job.id}-${jobRefresh}`} api={api} job={job} onEvidence={finding => void openEvidence(finding)} disabled={evidenceLoading || !!jobError} onError={onError} onFilterChange={() => { evidenceRequest.current?.abort(); setEvidence(null); setEvidenceError(''); setEvidenceLoading(false); }} />
            {!!job.result.skipped.length && <details><summary>Skipped files ({job.result.skipped.length})</summary><ul>{job.result.skipped.map((item, index) => <li key={index}><code>{item.path}</code>: {item.reason}</li>)}</ul></details>}
            <details><summary>Review limitations</summary><ul>{job.result.limitations.map((item, index) => <li key={index}>{item}</li>)}</ul></details>
          </>}
        </>}
      </section>
    </div>
    <ComparisonPanel key={repository.id} api={api} repositoryId={repository.id} selected={job} revision={historyRevision} onOpenJob={onOpenJob} onError={onError} />
    <HistoryData api={api} repositoryId={repository.id} jobId={job?.id ?? null} pending={!job || pending(job)} onError={onError} onChanged={() => {
      evidenceRequest.current?.abort(); setEvidence(null); setJob(null); setRefresh(value => value + 1); setHistoryRevision(value => value + 1); onDeleted?.();
    }} />
    {evidenceLoading && <p role="status" className="notice">Checking reviewed evidence against saved inputs…</p>}
    {evidenceError && <p role="alert" className="notice warning">{evidenceError}</p>}
    {evidence && <section className="panel review-evidence" aria-label="Validated finding evidence"><h2>{evidence.finding.path}:{evidence.finding.line_start}–{evidence.finding.line_end}</h2>
      <p>After-side evidence from the matching reviewed snapshot. Current files are not edited.</p><DiffViewer file={evidence.file} idPrefix="review-hunk" preserveFragment highlight={{ start: evidence.finding.line_start, end: evidence.finding.line_end }} /></section>}
  </section>;
}
