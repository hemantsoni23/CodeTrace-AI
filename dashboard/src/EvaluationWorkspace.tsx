import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiClient, errorText, type EvaluationCreate, type EvaluationDataset, type EvaluationEvidence, type EvaluationJob, type JudgmentCreate, type LocalModelOptions } from './api';
import { ModelControls } from './ModelControls';
import { EvaluationComparisonPanel } from './EvaluationComparisonPanel';

const pending = (job: EvaluationJob) => job.status === 'queued' || job.status === 'running';
const rate = (value: number | null | undefined) => value == null ? 'Not scored' : `${(100 * value).toFixed(1)}%`;
type Page = Awaited<ReturnType<ApiClient['evaluations']>>;
type Catalog = Awaited<ReturnType<ApiClient['evaluationDatasets']>>;

export function EvaluationWorkspace({ api, onError }: { api: ApiClient; onError: (error: unknown) => void }) {
  const [catalog, setCatalog] = useState<Catalog | null>(null), [datasetId, setDatasetId] = useState('');
  const [dataset, setDataset] = useState<EvaluationDataset | null>(null);
  const [split, setSplit] = useState<NonNullable<EvaluationCreate['split']>>('development');
  const [singleCase, setSingleCase] = useState('');
  const [provider, setProvider] = useState<'deterministic' | 'local_model'>('deterministic');
  const [model, setModel] = useState<LocalModelOptions | null>(null), [context, setContext] = useState<'diff_only' | 'diff_ast' | 'related'>('diff_only');
  const [maximum, setMaximum] = useState(3), [deadline, setDeadline] = useState(60);
  const [page, setPage] = useState<Page | null>(null), [offset, setOffset] = useState(0);
  const [statusFilter, setStatusFilter] = useState(''), [splitFilter, setSplitFilter] = useState('');
  const [selected, setSelected] = useState(''), [job, setJob] = useState<EvaluationJob | null>(null);
  const [casePin, setCasePin] = useState(''), [formOpen, setFormOpen] = useState(true);
  const [refresh, setRefresh] = useState(0), [busy, setBusy] = useState(false), [confirmDelete, setConfirmDelete] = useState(false);
  const [comparisonRevision, setComparisonRevision] = useState(0);
  const [error, setError] = useState('');
  const [failed, setFailed] = useState({ catalog: false, dataset: false, history: false, detail: false });
  const mutation = useRef<AbortController | null>(null), detailRead = useRef<AbortController | null>(null);
  const idempotency = useRef<{ identity: string; key: string } | null>(null);
  const fail = useCallback((failure: unknown) => { setError(errorText(failure)); onError(failure); }, [onError]);
  useEffect(() => () => mutation.current?.abort(), []);
  useEffect(() => setSingleCase(''), [datasetId, split]);
  useEffect(() => setCasePin(''), [selected]);

  useEffect(() => {
    const controller = new AbortController(); setCatalog(null); setFailed(value => ({ ...value, catalog: false }));
    void api.evaluationDatasets(controller.signal).then(value => {
      if (!controller.signal.aborted) { setCatalog(value); setDatasetId(current => current || value.items[0]?.id || ''); }
    }).catch(failure => { if (!controller.signal.aborted) { setFailed(value => ({ ...value, catalog: true })); fail(failure); } });
    return () => controller.abort();
  }, [api, fail, refresh]);
  useEffect(() => {
    const controller = new AbortController(); setDataset(null); setFailed(value => ({ ...value, dataset: false }));
    if (datasetId) void api.evaluationDataset(datasetId, controller.signal).then(value => {
      if (!controller.signal.aborted && value.id === datasetId) setDataset(value);
    }).catch(failure => { if (!controller.signal.aborted) { setFailed(value => ({ ...value, dataset: true })); fail(failure); } });
    return () => controller.abort();
  }, [api, datasetId, fail, refresh]);
  useEffect(() => {
    const controller = new AbortController(); setPage(null); setFailed(value => ({ ...value, history: false }));
    void api.evaluations(offset, statusFilter, splitFilter, controller.signal).then(value => {
      if (!controller.signal.aborted) setPage(value);
    }).catch(failure => { if (!controller.signal.aborted) { setFailed(value => ({ ...value, history: true })); fail(failure); } });
    return () => controller.abort();
  }, [api, offset, statusFilter, splitFilter, refresh, fail]);
  useEffect(() => {
    const controller = new AbortController(); detailRead.current = controller;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setJob(null); setConfirmDelete(false); setFailed(value => ({ ...value, detail: false }));
    async function load() {
      try {
        const value = await api.evaluation(selected, controller.signal);
        if (controller.signal.aborted) return;
        if (value.id !== selected) throw new Error('The service returned another evaluation. Refresh before continuing.');
        setJob(value);
        if (pending(value)) timer = setTimeout(() => void load(), 700);
      } catch (failure) { if (!controller.signal.aborted) { setFailed(value => ({ ...value, detail: true })); fail(failure); } }
    }
    if (selected && !busy) void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [api, selected, refresh, fail, busy]);

  const reload = () => { setError(''); setRefresh(value => value + 1); setComparisonRevision(value => value + 1); };
  function keyFor(identity: string) {
    if (idempotency.current?.identity !== identity) idempotency.current = { identity, key: crypto.randomUUID() };
    return idempotency.current.key;
  }
  async function act(action: (signal: AbortSignal) => Promise<EvaluationJob | null>, collapseForm = false) {
    mutation.current?.abort(); detailRead.current?.abort();
    const controller = new AbortController(); mutation.current = controller;
    setComparisonRevision(value => value + 1);
    setBusy(true); setError(''); setConfirmDelete(false);
    try {
      const value = await action(controller.signal);
      if (controller.signal.aborted) return;
      setSelected(value?.id ?? ''); setJob(value); setRefresh(current => current + 1);
      if (collapseForm) setFormOpen(false);
      idempotency.current = null;
    } catch (failure) { if (!controller.signal.aborted) fail(failure); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  function start() {
    if (!dataset) return;
    const payload: EvaluationCreate = { dataset_id: dataset.id, expected_sha256: dataset.sha256, split, provider, timeout_seconds: deadline,
      local_model: provider === 'local_model' ? model : null, case_ids: singleCase ? [singleCase] : [], context: { mode: provider === 'local_model' ? context : 'diff_only', max_related_files: provider === 'local_model' ? maximum : 3 } };
    void act(signal => api.startEvaluation(payload, keyFor(JSON.stringify(payload)), signal), true);
  }

  return <section className="repository-page evaluation-workspace" aria-label="Evaluation workspace">
    <p className="eyebrow">Synthetic evaluation</p><h1>Evaluate review behavior</h1>
    <p>Bundled fixtures run in disposable repositories through the shared worker. No repository registration is required. Draft labels and the public held-out split are not an independent benchmark.</p>
    {error && <p role="alert" className="notice error">{error} <button disabled={busy} onClick={reload}>Reload evaluations</button></p>}
    <details open={formOpen} onToggle={event => setFormOpen(event.currentTarget.open)}><summary>Configure a new evaluation</summary>
    <fieldset disabled={busy} className="model-controls"><legend>New evaluation</legend>
      <label>Evaluation dataset<select value={datasetId} onChange={event => setDatasetId(event.target.value)}>{catalog?.items.map(value => <option key={value.id} value={value.id}>{value.title} · v{value.version}</option>)}</select></label>
      {!catalog && (failed.catalog ? <p>Dataset catalog unavailable. Reload evaluations to try again.</p> : <p role="status">Loading bundled datasets…</p>)}{catalog && !catalog.items.length && <p>No bundled datasets are installed.</p>}
      {failed.dataset && <p>Selected dataset unavailable. Choose another dataset or reload evaluations.</p>}
      {dataset && <><p>{dataset.case_count} cases · {dataset.known_issues} known issues · labels: {dataset.label_status} · independently reviewed: {String(dataset.independently_reviewed)}</p><p className="footnote">Pinned dataset SHA-256: {dataset.sha256}</p>
        <details><summary>Dataset protocol and limits</summary><p>Labelled by: {dataset.labelled_by}</p><ul>{dataset.limitations.map(value => <li key={value}>{value}</li>)}</ul><p>Splits: {JSON.stringify(dataset.splits)} · labels: {JSON.stringify(dataset.labels)}</p></details></>}
      <div className="history-filters"><label>Evaluation split<select value={split} onChange={event => setSplit(event.target.value as typeof split)}><option value="development">Development</option><option value="held_out">Public designated held-out</option><option value="all">All cases</option></select></label>
        <label>Total evaluation deadline in seconds<input type="number" min={1} max={300} value={deadline} onChange={event => setDeadline(Number(event.target.value))} /></label>
        <label>Evaluation provider<select value={provider} onChange={event => { setProvider(event.target.value as typeof provider); setModel(null); }}><option value="deterministic">Offline PY001</option><option value="local_model">Explicit local model</option></select></label></div>
      <label>Cases to evaluate<select value={singleCase} onChange={event => setSingleCase(event.target.value)}><option value="">Entire selected split</option>{dataset?.cases.filter(value => split === 'all' || value.split === split).map(value => <option key={value.id} value={value.id}>{value.id} · {value.label}</option>)}</select></label>
      <p className="footnote">Choose one case for a short model smoke test. Subset metrics describe only those selected cases and cannot be presented as full-corpus results.</p>
      {provider === 'local_model' && <>
        <ModelControls api={api} onOptions={setModel} onError={onError} disabled={busy} />
        <label>Evaluation context mode<select value={context} onChange={event => setContext(event.target.value as typeof context)}><option value="diff_only">Diff only</option><option value="diff_ast">Diff and Python structure</option><option value="related">Diff, Python structure and related candidates</option></select></label>
        {context === 'related' && <label>Evaluation maximum related files<input type="number" min={1} max={5} value={maximum} onChange={event => setMaximum(Number(event.target.value))} /></label>}
        <p>Only synthetic fixture source is supplied. Retrieval builds a disposable index of this case, using the production context selector and shared byte budget. Available related files vary by case. No model quality score is assigned automatically.</p>
      </>}
      <button className="primary" disabled={!dataset || !Number.isInteger(deadline) || deadline < 1 || deadline > 300 || (provider === 'local_model' && (!model || !Number.isInteger(maximum) || maximum < 1 || maximum > 5))} onClick={start}>Start {provider === 'deterministic' ? 'deterministic' : 'local-model'} evaluation</button>
      <p className="footnote">One total cooperative deadline covers preparation, model calls and validation. Each model call also has its own deadline. Retrying a lost submission response with unchanged settings reuses its idempotency key.</p>
    </fieldset></details>
    <section aria-label="Evaluation history"><div className="section-heading"><h2>Evaluation history</h2><button disabled={busy} onClick={reload}>Refresh evaluations</button></div>
      <div className="history-filters"><label>Evaluation status filter<select disabled={busy} value={statusFilter} onChange={event => { setStatusFilter(event.target.value); setOffset(0); }}><option value="">All statuses</option>{['queued', 'running', 'completed', 'failed', 'cancelled', 'interrupted'].map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Evaluation split filter<select disabled={busy} value={splitFilter} onChange={event => { setSplitFilter(event.target.value); setOffset(0); }}><option value="">All splits</option><option value="development">Development</option><option value="held_out">Held-out</option><option value="all">All</option></select></label></div>
      {!page ? failed.history ? <p>Evaluation history unavailable. Reload evaluations to try again.</p> : <p role="status">Loading evaluations…</p> : <><p>{page.total} evaluation(s) · showing {page.items.length ? offset + 1 : 0}–{offset + page.items.length}. Selection stays pinned across pages.</p>
        {!page.total && <p>No evaluations match these filters.</p>}
        <ul className="evaluation-history">{page.items.map(value => <li key={value.id}><button disabled={busy} aria-current={value.id === selected ? 'true' : undefined} onClick={() => { setError(''); setSelected(value.id); setConfirmDelete(false); }}><strong>{value.dataset.id} · {value.options.provider} · {value.options.split}</strong><span>{value.status} · {value.processed_cases}/{value.total_cases} · {value.created_at}</span><small>{value.id}</small></button></li>)}</ul>
        <div className="actions"><button disabled={busy || offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous evaluations</button><button disabled={busy || offset + page.items.length >= page.total} onClick={() => setOffset(offset + 20)}>Next evaluations</button></div></>}
    </section>
    <EvaluationComparisonPanel api={api} selected={job} revision={comparisonRevision} disabled={busy} onOpen={setSelected} onError={onError} />
    {selected && <section aria-label="Evaluation detail" aria-busy={(!job && !failed.detail) || busy}><h2>Evaluation detail</h2><p className="footnote">Evaluation ID: {selected}</p>
      {!job ? failed.detail ? <p>Selected evaluation unavailable. Reload evaluations to try again.</p> : <p role="status">Loading selected evaluation…</p> : <><p role="status">{job.status} · {job.processed_cases}/{job.total_cases} cases attempted{job.cancel_requested ? ' · cancellation requested' : ''}</p>
        <p>Dataset {job.dataset.id} v{job.dataset.version} · {job.options.split} · backend {job.backend_version}</p><p className="footnote">Original dataset SHA-256: {job.dataset_sha256}</p>
        {job.retry_of && <p>Retry of {job.retry_of}</p>}{job.error_code && <p className="notice error">{job.error_code}: {job.error_message}</p>}
        <div className="actions">{pending(job) ? <button disabled={busy || job.cancel_requested} onClick={() => void act(signal => api.cancelEvaluation(job.id, signal))}>Cancel evaluation</button> : <>
          {['failed', 'cancelled', 'interrupted'].includes(job.status) && <button disabled={busy} onClick={() => void act(signal => api.retryEvaluation(job.id, keyFor(`retry:${job.id}`), signal))}>Retry evaluation</button>}
          <button disabled={busy} className="destructive" onClick={() => setConfirmDelete(true)}>Delete evaluation</button>
          <button disabled={busy} onClick={() => exportJob(job)}>Export evaluation JSON</button></>}</div>
        {confirmDelete && <fieldset aria-label="Delete evaluation confirmation"><legend>Delete this evaluation?</legend><p>This removes this job, report, judgments and submission key. Unreferenced saved dataset metadata is removed. Bundled fixtures, independent exports and database backups remain.</p><div className="actions"><button onClick={() => setConfirmDelete(false)}>Keep evaluation</button><button className="destructive" onClick={() => void act(async signal => { await api.deleteEvaluation(job.id, signal); return null; })}>Confirm evaluation deletion</button></div></fieldset>}
        {job.result && <EvaluationResult key={job.id} api={api} job={job} casePin={casePin} onCase={setCasePin} busy={busy} onError={fail} onSave={action => void act(action)} />}
      </>}
    </section>}
  </section>;
}

function exportJob(job: EvaluationJob) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(job, null, 2) + '\n'], { type: 'application/json' }));
  const link = document.createElement('a'); link.href = url; link.download = `codetrace-evaluation-${job.id}.json`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function EvaluationResult({ api, job, casePin, onCase, busy, onError, onSave }: { api: ApiClient; job: EvaluationJob; casePin: string; onCase: (value: string) => void; busy: boolean; onError: (failure: unknown) => void; onSave: (action: (signal: AbortSignal) => Promise<EvaluationJob>) => void }) {
  const report = job.result!;
  const caseId = report.cases.some(value => value.id === casePin) ? casePin : report.cases[0]?.id ?? '';
  const metrics = report.metrics, human = job.judgment_summary;
  const quality = report.configuration.provider === 'local_model' ? human : metrics;
  const outcome = report.cases.find(value => value.id === caseId);
  const revision = job.judgments?.find(value => value.case_id === caseId)?.revision ?? 0;
  return <>
    <h3>{report.configuration.provider === 'local_model' ? 'Human issue assignments' : 'Exact rule/anchor draft proxy'}</h3>
    <p>{report.metric_basis}</p>{human && <p>{human.judged_cases}/{human.eligible_cases} eligible cases judged · {human.pending_cases} pending · {human.uncertain_findings} uncertain findings. {human.complete ? 'All eligible cases have decisive judgments.' : 'Quality metrics stay blank until every eligible case is judged decisively.'}</p>}
    <dl className="evaluation-metrics"><div><dt>Precision</dt><dd>{rate(quality?.precision)}</dd></div><div><dt>Recall</dt><dd>{rate(quality?.recall)}</dd></div><div><dt>True / false positives / misses</dt><dd>{quality?.true_positives ?? '—'} / {quality?.false_positives ?? '—'} / {quality?.false_negatives ?? '—'}</dd></div><div><dt>False positives per clean change</dt><dd>{quality?.false_positives_per_clean_change ?? 'Not scored'}</dd></div>
      <div><dt>Known issues / clean / ambiguous cases</dt><dd>{metrics.known_issues} / {metrics.clean_cases} / {metrics.ambiguous_cases}</dd></div><div><dt>Completed / selected cases</dt><dd>{metrics.completed_cases} / {metrics.cases}</dd></div><div><dt>Failed / cancelled / not run</dt><dd>{metrics.failed_cases} / {metrics.cancelled_cases} / {metrics.not_run_cases}</dd></div><div><dt>Location validity</dt><dd>{rate(metrics.location_validity)} · {metrics.findings} findings</dd></div><div><dt>Skipped files / no-check cases</dt><dd>{metrics.skipped_files} / {metrics.no_checks_cases}</dd></div><div><dt>Mean / p95 case duration</dt><dd>{metrics.mean_duration_ms?.toFixed(1) ?? '—'} / {metrics.p95_duration_ms?.toFixed(1) ?? '—'} ms</dd></div></dl>
    <p className="footnote">Location validity is not usefulness. Durations include fixture preparation, context collection, analysis and cleanup. Provenance: {report.provenance.status.replaceAll('_', ' ')}. Judgments are local user decisions against draft labels, not independent ground truth.</p>
    <details><summary>Original configuration, environment and limitations</summary><pre className="source-excerpt">{JSON.stringify({ configuration: report.configuration, environment: report.environment, matching_policy: report.matching_policy }, null, 2)}</pre><ul>{report.limitations.map(value => <li key={value}>{value}</li>)}</ul></details>
    <label>Evaluation case<select disabled={busy} value={caseId} onChange={event => onCase(event.target.value)}>{report.cases.map(value => <option key={value.id} value={value.id}>{value.id} · {value.status} · {value.label}</option>)}</select></label>
    {outcome && <CaseResult key={`${job.id}:${caseId}:${revision}`} api={api} job={job} caseId={caseId} busy={busy} onError={onError} onSave={onSave} />}
  </>;
}

function CaseResult({ api, job, caseId, busy, onError, onSave }: { api: ApiClient; job: EvaluationJob; caseId: string; busy: boolean; onError: (failure: unknown) => void; onSave: (action: (signal: AbortSignal) => Promise<EvaluationJob>) => void }) {
  const outcome = job.result!.cases.find(value => value.id === caseId)!;
  const label = job.dataset.cases.find(value => value.id === caseId)!;
  const saved = job.judgments?.find(value => value.case_id === caseId);
  const [decisions, setDecisions] = useState<Record<string, string>>(() => Object.fromEntries(saved?.decisions?.map(value => [value.finding_id, value.verdict === 'match' ? `match:${value.issue_id}` : value.verdict]) ?? []));
  const [evidence, setEvidence] = useState<EvaluationEvidence | null>(null), [loading, setLoading] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  async function inspect() {
    request.current?.abort(); const controller = new AbortController(); request.current = controller; setEvidence(null); setLoading(true);
    try {
      const value = await api.evaluationEvidence(job.id, caseId, controller.signal);
      if (controller.signal.aborted) return;
      if (value.dataset_sha256 !== job.dataset_sha256 || value.case.id !== caseId) throw new Error('Evidence does not match the original dataset and case.');
      setEvidence(value);
    } catch (failure) { if (!controller.signal.aborted) onError(failure); }
    finally { if (!controller.signal.aborted) setLoading(false); }
  }
  const judgeable = job.options.provider === 'local_model' && job.status === 'completed' && label.label !== 'ambiguous' && outcome.status === 'completed';
  function save() {
    const payload: JudgmentCreate = { expected_revision: saved?.revision ?? 0, decisions: outcome.findings.map(finding => {
      const value = decisions[finding.id];
      return { finding_id: finding.id, verdict: value.startsWith('match:') ? 'match' : value as 'false_positive' | 'uncertain', issue_id: value.startsWith('match:') ? value.slice(6) : null };
    }) };
    onSave(signal => api.judgeEvaluation(job.id, caseId, payload, signal));
  }
  return <section aria-label="Evaluation case detail"><h3>{label.title}</h3><p>{label.rationale}</p><p>{outcome.status} · {outcome.duration_ms.toFixed(1)} ms · {outcome.checks_run} checks · {outcome.findings.length} findings{outcome.error_code ? ` · ${outcome.error_code}` : ''}</p>
    <h4>Expected issues</h4>{!label.issues.length && <p>{label.label === 'ambiguous' ? 'Ambiguous: excluded from quality scoring.' : 'No labelled issue. Additional plausible findings require a separate label audit; use uncertain where needed.'}</p>}<ul>{label.issues.map(issue => <li key={issue.id}><strong>{issue.id} · {issue.path}:{issue.line_start}–{issue.line_end}</strong><p>{issue.explanation}</p></li>)}</ul>
    <button disabled={busy || loading} onClick={() => void inspect()}>{loading ? 'Loading synthetic source…' : 'Inspect original synthetic source'}</button>
    {evidence && <div aria-label="Synthetic case evidence">{evidence.files.map(file => <div key={file.path}><h4>{file.path}</h4>{(['before', 'after'] as const).map(side => <details key={side} open><summary>{side}</summary><pre className="source-excerpt"><code>{file[side] === null ? '(absent)' : file[side]!.split('\n').map((line, index) => `${index + 1}  ${line}`).join('\n')}</code></pre></details>)}</div>)}</div>}
    {outcome.reviewer && <details><summary>Actual model and context for this case</summary><pre className="source-excerpt">{JSON.stringify(outcome.reviewer, null, 2)}</pre></details>}
    <ul>{outcome.limitations.map(value => <li key={value}>{value}</li>)}{outcome.skipped.map((value, i) => <li key={i}>{value.path}: {value.reason}</li>)}</ul>
    <fieldset disabled={busy}><legend>Original findings and judgments</legend>
      {outcome.findings.map(finding => <article key={finding.id}><h4>{finding.title}</h4><p>{finding.path}:{finding.line_start}–{finding.line_end} · {finding.rule_id} · {finding.severity}</p><p>{finding.description}</p><p>{finding.suggested_action}</p>
        {judgeable && <label>Judgment for {finding.id}<select value={decisions[finding.id] ?? ''} onChange={event => setDecisions(values => ({ ...values, [finding.id]: event.target.value }))}><option value="">Choose a decision</option><option value="false_positive">False positive against these labels</option><option value="uncertain">Uncertain / needs label audit</option>{label.issues.map(issue => <option key={issue.id} value={`match:${issue.id}`}>Matches {issue.id}</option>)}</select></label>}
      </article>)}
      {judgeable && <><p>Read the source and rationale before assigning an issue. Each issue can receive one match; duplicate suggestions must be marked false positive or uncertain. Saving an empty finding list explicitly confirms this case was inspected. Unmatched known issues remain misses once all judgments are complete.</p><button disabled={!evidence || outcome.findings.some(value => !decisions[value.id])} onClick={save}>Save case judgment</button>{saved?.decisions != null && <button onClick={() => onSave(signal => api.clearEvaluationJudgment(job.id, caseId, saved.revision, signal))}>Clear case judgment</button>}</>}
    </fieldset>
  </section>;
}
