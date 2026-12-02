import { ReviewSourceLabels } from './ProvenancePanel';
import { useEffect, useRef, useState } from 'react';
import { ApiClient, errorText, type Finding, type FindingFeedback, type ReviewJob } from './api';
import { FindingFilters } from './FindingFilters';
import { emptyFindingFilters, matchesFinding } from './reviews';

export function FindingCards({ api, job, onEvidence, disabled, onError, onFilterChange }: {
  api: ApiClient; job: ReviewJob; onEvidence: (finding: Finding) => void; disabled: boolean; onError: (error: unknown) => void; onFilterChange?: () => void;
}) {
  const [ratings, setRatings] = useState<Record<string, FindingFeedback>>({});
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [filters, setFilters] = useState({ ...emptyFindingFilters });
  const findings = job.result?.findings ?? [];
  const visible = findings.filter(finding => matchesFinding(finding, filters));
  useEffect(() => {
    const controller = new AbortController();
    setRatings({}); setLoading(true); setError('');
    void api.feedback(job.id, controller.signal).then(page => {
      if (!controller.signal.aborted) setRatings(Object.fromEntries(page.items.map(item => [item.finding_id, item])));
    }).catch(error => { if (!controller.signal.aborted) { setError(errorText(error)); onError(error); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [api, job.id, onError, refresh]);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  async function rate(id: string, rating: FindingFeedback['rating']) {
    const controller = new AbortController(); request.current = controller;
    setSaving(true); setError('');
    try {
      const value = await api.setFeedback(job.id, id, rating, controller.signal);
      if (!controller.signal.aborted) setRatings(items => ({ ...items, [id]: value }));
    } catch (error) { if (!controller.signal.aborted) { setError(errorText(error)); onError(error); } }
    finally { if (!controller.signal.aborted) setSaving(false); }
  }
  return <div className="findings" aria-label="Review findings">
    <FindingFilters value={filters} onChange={value => { setFilters(value); onFilterChange?.(); }} />
    <p className="footnote">Showing {visible.length} of {findings.length} retained findings. Filters affect this view only; check and finding totals are unchanged.</p>
    {error && <p role="alert" className="notice error">{error} <button onClick={() => setRefresh(value => value + 1)}>Reload feedback</button></p>}
    {!visible.length && <p className="empty">{findings.length ? 'No findings match these filters.' : 'No retained findings in this run.'}</p>}
    {visible.map(finding => <article className="finding" key={finding.id} data-finding-id={finding.id}>
      <p className="eyebrow">{finding.rule_id} · {finding.category} · {finding.severity} · source {finding.source_attribution}</p>
      <h3>{finding.title}</h3><p>{finding.description}</p><p>{finding.evidence}</p><p><strong>Suggested action:</strong> {finding.suggested_action}</p>
      <button disabled={disabled} onClick={() => onEvidence(finding)}>Open evidence · {finding.path}:{finding.line_start}–{finding.line_end}</button>
      <ReviewSourceLabels api={api} job={job} path={finding.path} onError={onError} />
      <p className="footnote">Finding ID {finding.id} · after-side · {finding.location_status}</p>
      <label>Feedback for {finding.path}:{finding.line_start}<select value={ratings[finding.id]?.rating ?? ''} disabled={loading || saving || !!error}
        onChange={event => void rate(finding.id, event.target.value as FindingFeedback['rating'])}>
        <option value="" disabled>Not rated</option><option value="useful">Useful</option><option value="not_useful">Not useful</option><option value="unresolved">Unresolved</option>
      </select></label>
      {ratings[finding.id] && <p className="footnote">Saved {new Date(ratings[finding.id].updated_at).toLocaleString()}. Feedback is a usefulness signal, not a correctness label.</p>}
    </article>)}
  </div>;
}
