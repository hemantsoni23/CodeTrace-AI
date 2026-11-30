import { useEffect, useRef, useState } from 'react';
import { ApiClient, errorText, type RetentionSettings } from './api';

export function HistoryData({ api, repositoryId, jobId, pending, onChanged, onError }: {
  api: ApiClient; repositoryId: string; jobId: string | null; pending: boolean; onChanged: () => void; onError: (error: unknown) => void;
}) {
  const [policy, setPolicy] = useState<RetentionSettings | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const [action, setAction] = useState<'job' | 'repository' | 'all' | 'policy' | 'prune'>('job');
  const targetJob = useRef<string | null>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    void api.retention(controller.signal).then(value => { if (!controller.signal.aborted) setPolicy(value); })
      .catch(error => { if (!controller.signal.aborted) { setError(errorText(error)); onError(error); } });
    return () => { controller.abort(); request.current?.abort(); };
  }, [api, onError, refresh]);
  function confirm(value: typeof action) { targetJob.current = jobId; setAction(value); setError(''); dialog.current?.showModal(); }
  async function apply() {
    const controller = new AbortController(); request.current = controller;
    setBusy(true); setError(''); setNotice('');
    try {
      if (action === 'policy') {
        await api.saveRetention(policy!, controller.signal);
        if (!controller.signal.aborted) setNotice('Global retention saved. Enabled limits automatically prune finished runs at startup and approximately every minute.');
      } else {
        const result = action === 'prune' ? await api.prune(controller.signal)
          : action === 'job' ? await api.deleteJob(targetJob.current!, controller.signal)
          : await api.clearHistory(action === 'repository' ? repositoryId : null, controller.signal);
        if (!controller.signal.aborted) { setNotice(`Deleted ${result.deleted_jobs} finished review(s); ${result.pending_jobs} pending job(s) preserved in this deletion scope.`); onChanged(); }
      }
      if (!controller.signal.aborted) dialog.current?.close();
    } catch (error) { if (!controller.signal.aborted) { setError(errorText(error)); onError(error); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <details className="panel history-data"><summary>History storage and retention</summary>
    <p>Stored locally: job metadata, paths, fingerprints, static findings, skips, errors, and usefulness ratings. Full source, diffs, and prompts are not retained. Source attribution stays unknown.</p>
    <p>Deletion removes jobs, findings, feedback, and submission keys. Retry children remain with an empty parent link. Repository registrations and source/Git files stay intact. Independent backups and opened editor documents can retain older data.</p>
    <p>Automatic review pruning is disabled by default. Reviews and index jobs share a 1,000-job capacity. These controls delete finished review data; manage index metadata and index jobs separately on the Index page.</p>
    {policy && <form onSubmit={event => { event.preventDefault(); confirm('policy'); }}><h3>Global automatic retention</h3>
      <div className="history-filters"><label>Maximum age in days<input type="number" min={1} max={3650} value={policy.max_age_days ?? ''} placeholder="No age limit" onChange={event => setPolicy({ ...policy, max_age_days: event.target.value ? Number(event.target.value) : null })} /></label>
        <label>Maximum finished jobs<input type="number" min={1} max={1000} value={policy.max_terminal_jobs ?? ''} placeholder="No count limit" onChange={event => setPolicy({ ...policy, max_terminal_jobs: event.target.value ? Number(event.target.value) : null })} /></label></div>
      <p>Blank fields disable that limit. Enabled limits apply across all repositories, using finish time and keeping the newest finished runs. Pending jobs never expire automatically.</p>
      <button disabled={busy}>Save retention settings</button></form>}
    <div className="actions"><button disabled={busy || !jobId || pending} onClick={() => confirm('job')}>Delete selected review</button>
      <button disabled={busy} onClick={() => confirm('repository')}>Clear this repository’s finished history</button>
      <button disabled={busy} onClick={() => confirm('all')}>Clear all finished history</button><button disabled={busy} onClick={() => confirm('prune')}>Prune using saved policy</button></div>
    {notice && <p role="status" className="notice">{notice}</p>}
    {error && !dialog.current?.open && <p role="alert" className="notice error">{error} <button onClick={() => setRefresh(value => value + 1)}>Reload retention settings</button></p>}
    <dialog ref={dialog} aria-labelledby="history-confirm-heading" onCancel={event => { if (busy) event.preventDefault(); }}><h2 id="history-confirm-heading">{action === 'policy' ? 'Save global automatic retention?' : 'Delete finished review data?'}</h2>
      <p>{action === 'policy' ? 'Enabled limits can permanently delete finished history across all repositories at startup and during service maintenance.' : action === 'job' ? `Delete review ${jobId} and its findings/feedback.` : action === 'repository' ? 'Delete all finished reviews for this repository.' : action === 'all' ? 'Delete all finished reviews across every repository.' : 'Delete finished runs that exceed the currently saved global retention policy.'}</p>
      <p>This cannot be undone in CodeTrace. Repository files stay intact. Queued/running jobs are preserved; backups are managed separately.</p>
      <div className="actions"><button disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button><button className="destructive" disabled={busy} onClick={() => void apply()}>{busy ? 'Applying…' : 'Confirm history action'}</button></div>
      {error && <p role="alert" className="notice error">{error}</p>}
    </dialog>
  </details>;
}
