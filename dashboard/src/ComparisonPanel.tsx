import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiClient, ApiError, errorText, type DiffFile, type Finding, type ReviewComparison, type ReviewJob } from './api';
import { comparisonGroups, comparisonMetadata, reviewUuid, sameReviewTarget, validateComparison } from './comparison';
import { DiffViewer } from './DiffViewer';
import { FindingFilters } from './FindingFilters';
import { emptyFindingFilters, evidenceFile } from './reviews';

export function ComparisonPanel({ api, repositoryId, selected, revision, onOpenJob, onError }: {
  api: ApiClient; repositoryId: string; selected: ReviewJob | null; revision: number;
  onOpenJob: (id: string) => void; onError: (error: unknown) => void;
}) {
  const [baseline, setBaseline] = useState(''), [candidate, setCandidate] = useState('');
  const [value, setValue] = useState<ReviewComparison | null>(null);
  const [filters, setFilters] = useState({ ...emptyFindingFilters }), [status, setStatus] = useState('');
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false);
  const [source, setSource] = useState<{ file: DiffFile; finding: Finding; side: string } | null>(null);
  const [sourceBusy, setSourceBusy] = useState(false);
  const request = useRef<AbortController | null>(null), sourceRequest = useRef<AbortController | null>(null);
  const previousRevision = useRef(revision);
  useEffect(() => () => { request.current?.abort(); sourceRequest.current?.abort(); }, [api, repositoryId]);
  function clearSource() { sourceRequest.current?.abort(); setSource(null); setSourceBusy(false); }
  function invalidate(message = '') { request.current?.abort(); clearSource(); setBusy(false); setValue(null); setError(''); setNotice(message); }
  useEffect(() => {
    if (previousRevision.current !== revision) { previousRevision.current = revision; invalidate('History changed. Compare again to check the retained reviews.'); }
  }, [revision]);
  function choose(side: 'baseline' | 'candidate', id: string) {
    invalidate(); (side === 'baseline' ? setBaseline : setCandidate)(id.trim().toLowerCase());
  }
  async function compare(event: FormEvent) {
    event.preventDefault();
    if (!reviewUuid.test(baseline) || !reviewUuid.test(candidate) || baseline === candidate) return;
    invalidate(); const controller = new AbortController(); request.current = controller; setBusy(true);
    try {
      const result = await api.compareReviews(baseline, candidate, controller.signal);
      if (controller.signal.aborted) return;
      validateComparison(result, repositoryId, baseline, candidate); setValue(result);
    } catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function evidence(run: ReviewJob, finding: Finding, side: string) {
    clearSource(); setError(''); const controller = new AbortController(); sourceRequest.current = controller; setSourceBusy(true);
    try {
      const current = await api.job(run.id, controller.signal);
      const retained = current.result?.findings?.find(item => item.id === finding.id && item.fingerprint === finding.fingerprint);
      if (!sameReviewTarget(run, current) || !retained) throw new ApiError('COMPARISON_CHANGED', 'The retained review no longer matches this comparison. Compare again.');
      const diff = await api.reviewEvidence(current, controller.signal);
      if (!controller.signal.aborted) setSource({ file: evidenceFile(current, retained, diff), finding: retained, side });
    } catch (failure) {
      if (!controller.signal.aborted) {
        if (failure instanceof ApiError && failure.code === 'JOB_NOT_FOUND') { setValue(null); setNotice('A compared review was removed. Refresh history and compare again.'); }
        setError(failure instanceof ApiError && failure.code === 'SNAPSHOT_CHANGED' ? 'Comparison evidence is stale. The historical result remains available; current source was not opened.' : errorText(failure)); onError(failure);
      }
    } finally { if (!controller.signal.aborted) setSourceBusy(false); }
  }
  const groups = value ? comparisonGroups(value, status, filters) : [];
  return <section className="panel comparison-panel" aria-labelledby="comparison-heading">
    <h2 id="comparison-heading">Compare saved reviews</h2>
    <p>Choose two completed runs from this repository. Added, resolved and persisting describe finding candidates; they do not verify bugs or fixes.</p>
    <form onSubmit={compare}>
      <div className="comparison-inputs">{(['baseline', 'candidate'] as const).map(side => <div key={side}>
        <label>{side === 'baseline' ? 'Baseline review ID' : 'Candidate review ID'}<input required pattern={reviewUuid.source} value={side === 'baseline' ? baseline : candidate} onChange={event => choose(side, event.target.value)} spellCheck={false} autoComplete="off" /></label>
        <button type="button" disabled={selected?.status !== 'completed'} onClick={() => choose(side, selected!.id)}>Use selected review as {side}</button>
      </div>)}</div>
      <div className="actions"><button type="submit" disabled={busy || !reviewUuid.test(baseline) || !reviewUuid.test(candidate) || baseline === candidate}>Compare reviews</button>
        <button type="button" onClick={() => { invalidate(); setBaseline(candidate); setCandidate(baseline); }}>Swap reviews</button>
        <button type="button" onClick={() => { invalidate(); setBaseline(''); setCandidate(''); }}>Clear comparison</button>
        {busy && <button type="button" onClick={() => invalidate('Comparison request cancelled. Saved reviews are unchanged.')}>Cancel comparison request</button>}</div>
    </form>
    <p className="footnote">IDs stay selected while you browse history. Refresh history or compare again after another client changes it. Selections and reports stay in memory.</p>
    {busy && <p role="status">Comparing retained reviews…</p>}
    {notice && <p role="status" className="notice">{notice}</p>}
    {error && <p role="alert" className="notice warning">{error}</p>}
    {value && <section aria-label="Saved review comparison">
      <p className="comparison-counts">Full comparison: {value.counts.added} added · {value.counts.resolved} resolved · {value.counts.persisting} persisting · {value.counts.ambiguous} ambiguous groups</p>
      <p>{value.counts.baseline_findings} baseline / {value.counts.candidate_findings} candidate findings · calculated {new Date(value.computed_at).toLocaleString()}</p>
      <p>Saved input differences: {value.input_differences.join(', ') || 'none'}. Reviewer/context differences: {value.configuration_differences.join(', ') || 'none'}.</p>
      <div className="comparison-inputs">{[value.baseline, value.candidate].map((run, side) => <section key={run.id}>
        <h3>{side ? 'Candidate' : 'Baseline'} · {run.scope}</h3><p className="footnote">Review {run.id}<br />Snapshot {run.snapshot_hash}</p>
        <button onClick={() => onOpenJob(run.id)}>Open {side ? 'candidate' : 'baseline'} review</button>
        <details><summary>{side ? 'Candidate' : 'Baseline'} configuration and coverage</summary><pre>{comparisonMetadata(run)}</pre></details>
      </section>)}</div>
      <details><summary>Comparison matching and limits</summary><p>{value.matching_version} · {value.matching_fields.join(', ')}</p><ul>{value.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul></details>
      <label>Comparison group<select value={status} onChange={event => { clearSource(); setStatus(event.target.value); }}><option value="">All groups</option>{['added','resolved','persisting','ambiguous'].map(item => <option key={item}>{item}</option>)}</select></label>
      <FindingFilters label="Comparison finding filters" value={filters} onChange={next => { clearSource(); setFilters(next); }} />
      <p className="footnote">Showing {groups.length} of {value.groups.length} groups. A matching member keeps the whole group visible; full counts above do not change.</p>
      {!groups.length && <p className="empty">{value.groups.length ? 'No comparison groups match these filters.' : 'Neither retained run has finding candidates.'}</p>}
      {groups.map(group => <article key={group.match_key} className="comparison-group"><h3>{group.status} candidates</h3>
        <div className="comparison-inputs">{[value.baseline, value.candidate].map((run, side) => <section key={run.id}><h4>{side ? 'Candidate' : 'Baseline'}</h4>
          {(side ? group.candidate_finding_ids : group.baseline_finding_ids).map(id => {
            const finding = run.result!.findings!.find(item => item.id === id)!;
            return <div className="comparison-finding" key={id}><p><strong>{finding.title}</strong></p><p>{finding.path}:{finding.line_start}–{finding.line_end} · {finding.rule_id} · {finding.category} · {finding.severity}</p><p>{finding.description}</p>
              <p className="footnote">Finding {id} · source {finding.source_attribution}</p><button disabled={sourceBusy} onClick={() => void evidence(run, finding, side ? 'candidate' : 'baseline')}>Check {side ? 'candidate' : 'baseline'} evidence · {finding.path}:{finding.line_start}</button></div>;
          })}
          {!(side ? group.candidate_finding_ids : group.baseline_finding_ids).length && <p className="muted">No matching candidate on this side.</p>}
        </section>)}</div></article>)}
    </section>}
    {sourceBusy && <p role="status">Rechecking retained review and saved evidence…</p>}
    {source && <section aria-label="Comparison finding evidence"><h3>{source.side} evidence · {source.finding.path}:{source.finding.line_start}–{source.finding.line_end}</h3>
      <p>Rechecked against this side’s original scope, snapshot and full untracked selection. Files are unchanged.</p>
      <DiffViewer file={source.file} preserveFragment idPrefix="comparison-hunk" highlight={{ start: source.finding.line_start, end: source.finding.line_end }} /></section>}
  </section>;
}
