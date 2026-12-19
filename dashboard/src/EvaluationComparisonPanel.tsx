import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiClient, errorText, type EvaluationComparison, type EvaluationJob } from './api';

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const qualityNames = ['true_positives', 'false_positives', 'false_negatives', 'precision', 'recall', 'false_positives_per_clean_change'];
const structuralNames = ['completed_cases', 'failed_cases', 'cancelled_cases', 'not_run_cases', 'findings', 'skipped_files', 'no_checks_cases', 'location_validity', 'completion_rate', 'failure_rate', 'mean_duration_ms', 'p95_duration_ms', 'duration_ms'];
const titles: Record<string, string> = { true_positives: 'True positives', false_positives: 'False positives', false_negatives: 'Misses', precision: 'Precision', recall: 'Recall', false_positives_per_clean_change: 'False positives per clean change', completed_cases: 'Completed cases', failed_cases: 'Failed cases', cancelled_cases: 'Cancelled cases', not_run_cases: 'Not-run cases', findings: 'Findings', skipped_files: 'Skipped files', no_checks_cases: 'No-check cases', location_validity: 'Location validity', completion_rate: 'Completion rate', failure_rate: 'Failure rate', mean_duration_ms: 'Mean case time', p95_duration_ms: 'p95 case time', duration_ms: 'Total run time' };

export function validateEvaluationComparison(value: EvaluationComparison, baseline: string, candidate: string) {
  const invalid = () => { throw new Error('The evaluation comparison does not match the selected runs or metric contract. Compare again.'); };
  if (value.format_version !== 1 || value.comparison_policy !== 'same_cases_and_scoring_v1' || value.baseline.id !== baseline || value.candidate.id !== candidate || baseline === candidate || value.baseline.dataset_sha256 !== value.dataset.sha256 || value.candidate.dataset_sha256 !== value.dataset.sha256 || !Number.isInteger(value.selected_cases) || value.selected_cases < 1 || value.selected_cases > 100 || value.cases.length !== value.selected_cases || new Set(value.cases.map(row => row.id)).size !== value.selected_cases) invalid();
  if (value.cases.reduce((total, row) => total + row.known_issues, 0) !== value.known_issues || value.cases.filter(row => row.label === 'clean').length !== value.clean_cases || value.cases.filter(row => row.label === 'ambiguous').length !== value.ambiguous_cases) invalid();
  for (const run of [value.baseline, value.candidate]) {
    if (run.metrics.cases !== value.selected_cases || run.metrics.known_issues !== value.known_issues || run.metrics.clean_cases !== value.clean_cases || run.metrics.ambiguous_cases !== value.ambiguous_cases) invalid();
  }
  const comparable = value.baseline.quality.available && value.candidate.quality.available && value.baseline.quality.policy === value.candidate.quality.policy;
  if (value.quality_comparable !== comparable || (comparable && value.quality_blockers.length !== 0) || (!comparable && value.quality_blockers.length === 0)) invalid();
  for (const [metrics, names, quality] of [[value.structural_deltas, structuralNames, false], [value.quality_deltas, qualityNames, true]] as const) {
    if (metrics.length !== names.length || names.some(name => !metrics.some(metric => metric.name === name))) invalid();
    for (const metric of metrics) {
      const left = quality ? value.baseline.quality : metric.name === 'duration_ms' ? value.baseline : value.baseline.metrics;
      const right = quality ? value.candidate.quality : metric.name === 'duration_ms' ? value.candidate : value.candidate.metrics;
      if (metric.baseline !== (left as unknown as Record<string, unknown>)[metric.name] || metric.candidate !== (right as unknown as Record<string, unknown>)[metric.name]) invalid();
      for (const number of [metric.baseline, metric.candidate, metric.delta]) if (number !== null && !Number.isFinite(number)) invalid();
      const expected = (!quality || comparable) && metric.baseline !== null && metric.candidate !== null ? metric.candidate - metric.baseline : null;
      if (metric.delta !== expected) invalid();
    }
  }
}

function number(value: number | null, name: string, delta = false) {
  if (value === null) return 'Unavailable';
  const sign = delta && value > 0 ? '+' : '';
  if (['precision', 'recall', 'location_validity', 'completion_rate', 'failure_rate'].includes(name)) return `${sign}${(value * 100).toFixed(1)}${delta ? ' pp' : '%'}`;
  if (name.endsWith('_ms')) return `${sign}${value.toFixed(1)} ms`;
  return `${sign}${Number.isInteger(value) ? value : value.toFixed(3)}`;
}

export function EvaluationComparisonPanel({ api, selected, revision, disabled, onOpen, onError }: {
  api: ApiClient; selected: EvaluationJob | null; revision: number; disabled: boolean; onOpen: (id: string) => void; onError: (failure: unknown) => void;
}) {
  const [baseline, setBaseline] = useState(''), [candidate, setCandidate] = useState('');
  const [value, setValue] = useState<EvaluationComparison | null>(null), [busy, setBusy] = useState(false);
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [filter, setFilter] = useState('');
  const request = useRef<AbortController | null>(null), previous = useRef(revision);
  useEffect(() => () => request.current?.abort(), [api]);
  function invalidate(message = '') { request.current?.abort(); setValue(null); setBusy(false); setError(''); setNotice(message); }
  useEffect(() => { if (revision !== previous.current) { previous.current = revision; invalidate('Evaluation history or judgments changed. Compare again to refresh the saved results.'); } }, [revision]);
  function choose(side: 'baseline' | 'candidate', id: string) { invalidate(); (side === 'baseline' ? setBaseline : setCandidate)(id.trim().toLowerCase()); }
  async function compare(event: FormEvent) {
    event.preventDefault();
    if (!uuid.test(baseline) || !uuid.test(candidate) || baseline === candidate) return;
    invalidate(); const controller = new AbortController(); request.current = controller; setBusy(true);
    try {
      const report = await api.compareEvaluations(baseline, candidate, controller.signal);
      if (controller.signal.aborted) return;
      validateEvaluationComparison(report, baseline, candidate); setValue(report);
    } catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  function exportReport() {
    if (!value) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2) + '\n'], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url; link.download = `codetrace-evaluation-comparison-${value.baseline.id}-${value.candidate.id}.json`; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const rows = value?.cases.filter(row => !filter || (filter === 'changed' ? row.changed_fields.length > 0 : row.label === filter)) ?? [];
  const selectable = selected && selected.result && ['completed', 'failed', 'cancelled'].includes(selected.status);
  return <section className="panel evaluation-comparison" aria-label="Compare evaluations">
    <h2>Compare evaluations</h2><p>Choose two saved terminal reports with the same dataset hash, labels and selected cases. No cases are silently intersected. Delta means candidate minus baseline.</p>
    <form onSubmit={event => void compare(event)}><fieldset disabled={disabled}>
      <legend>Comparison selection</legend><div className="comparison-inputs">{(['baseline', 'candidate'] as const).map(side => <div key={side}>
        <label>{side === 'baseline' ? 'Baseline evaluation ID' : 'Candidate evaluation ID'}<input value={side === 'baseline' ? baseline : candidate} pattern={uuid.source} required spellCheck={false} autoComplete="off" onChange={event => choose(side, event.target.value)} /></label>
        <button type="button" disabled={!selectable} onClick={() => choose(side, selected!.id)}>Use selected evaluation as {side}</button>
      </div>)}</div><div className="actions"><button type="submit" disabled={busy || !uuid.test(baseline) || !uuid.test(candidate) || baseline === candidate}>Compare evaluation reports</button>
        <button type="button" onClick={() => { invalidate(); setBaseline(candidate); setCandidate(baseline); }}>Swap evaluations</button>
        <button type="button" onClick={() => { invalidate(); setBaseline(''); setCandidate(''); }}>Clear evaluation comparison</button>
        {busy && <button type="button" onClick={() => invalidate('Comparison read cancelled. Saved evaluations remain available.')}>Cancel evaluation comparison</button>}</div>
    </fieldset></form>
    <p className="footnote">Pins survive browsing and history filters. Explicit refresh, local history mutations and judgment edits invalidate the displayed comparison. Other clients' changes require another read. No model is called.</p>
    {busy && <p role="status">Comparing evaluation reports…</p>}{notice && <p role="status" className="notice">{notice}</p>}{error && <p role="alert" className="notice error">{error}</p>}
    {value && <section aria-label="Evaluation comparison report">
      <p>{value.selected_cases} selected cases · {value.known_issues} known issues · {value.clean_cases} clean · {value.ambiguous_cases} ambiguous. Calculated {value.computed_at}.</p>
      <p className="footnote">Dataset {value.dataset.id} v{value.dataset.version} · SHA-256 {value.dataset.sha256}. Labels: {value.dataset.label_status}; independently reviewed: {String(value.dataset.independently_reviewed)}.</p>
      <div className="comparison-inputs">{[value.baseline, value.candidate].map((run, index) => <section key={run.id}><h3>{index ? 'Candidate' : 'Baseline'} · {run.options.provider} · {run.options.provider === 'deterministic' ? 'PY001' : run.options.context?.mode ?? 'diff_only'}</h3><p className="footnote">{run.id}</p><p>{run.status} · scoring: {run.quality.basis.replaceAll('_', ' ')} · {run.quality.available ? 'quality available' : run.status !== 'completed' ? 'quality unavailable: evaluation incomplete' : `${run.quality.pending_cases} cases pending, ${run.quality.uncertain_findings} uncertain findings`}</p>
        <button disabled={disabled} onClick={() => onOpen(run.id)}>Open {index ? 'candidate' : 'baseline'} evaluation</button>
        <details><summary>{index ? 'Candidate' : 'Baseline'} original configuration and environment</summary><pre className="source-excerpt">{JSON.stringify(run, null, 2)}</pre></details>
      </section>)}</div>
      <p>Configuration differences: {value.configuration_differences.join(', ') || 'none'}. Environment differences: {value.environment_differences.join(', ') || 'none'}.</p>
      <p className={`notice ${value.quality_comparable ? '' : 'warning'}`}>{value.quality_comparable ? 'Quality deltas use the same scoring method and completed selected cases.' : `Quality deltas unavailable: ${value.quality_blockers.map(item => item.replaceAll('_', ' ')).join('; ')}.`}</p>
      <div className="actions"><button onClick={exportReport}>Export evaluation comparison JSON</button></div>
      <MetricTable label="Execution and coverage comparison" metrics={value.structural_deltas} />
      <MetricTable label="Quality comparison" metrics={value.quality_deltas} />
      <details><summary>Evaluation comparison method and limits</summary><p>{value.comparison_policy}</p><ul>{value.warnings.map((item, index) => <li key={index}>{item}</li>)}</ul></details>
      <label>Comparison case filter<select value={filter} onChange={event => setFilter(event.target.value)}><option value="">All selected cases</option><option value="changed">Coverage, context or counts changed</option><option value="issue">Issue cases</option><option value="clean">Clean cases</option><option value="ambiguous">Ambiguous cases</option></select></label>
      <p>Showing {rows.length} of {value.cases.length} cases. Full metrics above do not change with this view filter.</p>
      {!rows.length && <p>No cases match this view filter.</p>}
      {rows.map(row => <article key={row.id} className="comparison-group"><h3>{row.id} · {row.label}</h3><p>{row.title} · {row.known_issues} known issue(s).</p><p>Changed fields: {row.changed_fields.join(', ') || 'none'}.</p>
        <div className="comparison-inputs">{[row.baseline, row.candidate].map((result, index) => <section key={index}><h4>{index ? 'Candidate' : 'Baseline'}</h4><p>{result.status}{result.error_code ? ` · ${result.error_code}` : ''} · {result.checks_run} checks · {result.findings} findings · {result.skipped_files} skipped files · {result.duration_ms.toFixed(1)} ms</p><p>Matches / false positives / misses: {result.true_positives ?? '—'} / {result.false_positives ?? '—'} / {result.false_negatives ?? '—'}</p>
          {result.model && <p>Model {result.model} · runtime {result.runtime_version ?? 'unknown'} · requested {result.requested_context ?? 'unknown'}, effective {result.effective_context ?? 'unknown'} · {result.context_bytes ?? 'unknown'} bytes · {result.related_files ?? 0} related files.</p>}
          <p className="footnote">Snapshot {result.snapshot_hash ?? 'unavailable'}{result.model_digest ? ` · model digest ${result.model_digest}` : ''}{result.judgment_revision !== null ? ` · judgment revision ${result.judgment_revision}` : ''}</p>
        </section>)}</div>
      </article>)}
    </section>}
  </section>;
}

function MetricTable({ label, metrics }: { label: string; metrics: EvaluationComparison['structural_deltas'] }) {
  return <section aria-label={label}><h3>{label}</h3><p className="table-hint">Scroll the table horizontally to see all columns on a narrow screen.</p><div className="comparison-table-scroll" role="region" aria-label={`${label} table`} tabIndex={0}><table><thead><tr><th scope="col">Metric</th><th scope="col">Baseline</th><th scope="col">Candidate</th><th scope="col">Delta</th></tr></thead><tbody>{metrics.map(metric => <tr key={metric.name}><th scope="row">{titles[metric.name]}</th><td>{number(metric.baseline, metric.name)}</td><td>{number(metric.candidate, metric.name)}</td><td>{number(metric.delta, metric.name, true)}</td></tr>)}</tbody></table></div></section>;
}
