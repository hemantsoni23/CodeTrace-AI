import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiClient, ApiError, errorText, type Repository, type Status, type ReviewCreate } from './api';
import { ChangesView } from './ChangesView';
import { Registration } from './Registration';
import { ProvenancePanel } from './ProvenancePanel';
import { IndexPanel } from './IndexPanel';
import { ReviewWorkspace } from './ReviewWorkspace';
import { EvaluationWorkspace } from './EvaluationWorkspace';
import { ThemeControl } from './ThemeControl';
import { reviewIdFromHash } from './reviews';

const defaultApi = new ApiClient();

export function App({ api = defaultApi }: { api?: ApiClient }) {
  const [phase, setPhase] = useState<'checking' | 'signedOut' | 'ready' | 'offline'>('checking');
  const [message, setMessage] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [signingIn, setSigningIn] = useState(false);

  useEffect(() => {
    let current = true;
    setPhase('checking'); setMessage('');
    void api.health().then(() => api.restore()).then(() => {
      if (current) setPhase('ready');
    }).catch(error => {
      if (!current) return;
      if (error instanceof ApiError && error.status === 401) setPhase('signedOut');
      else { setPhase('offline'); setMessage(errorText(error)); }
    });
    return () => { current = false; };
  }, [api, attempt]);

  const handleError = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      api.clearSession(); setPhase('signedOut'); setMessage('Your session ended. Enter your local token to reconnect.');
    }
  }, [api]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSigningIn(true); setMessage('');
    const input = event.currentTarget.elements.namedItem('token') as HTMLInputElement;
    const token = input.value.trim();
    input.value = '';
    try { await api.signIn(token); setPhase('ready'); }
    catch (error) { setMessage(errorText(error)); }
    finally { setSigningIn(false); }
  }

  return <>
    <a className="skip-link" href="#main">Skip to main content</a>
    <header className="topbar"><a className="brand" href="/" aria-label="CodeTrace home"><span className="brand-icon">ct</span>CodeTrace</a>
      <span className="local-label">Local workspace</span><span className="topbar-note">Saved Python changes</span><ThemeControl /></header>
    {phase === 'ready' ? <Workspace api={api} onError={handleError} onSignOut={() => { setPhase('signedOut'); setMessage(''); }} /> :
      <main id="main" className="welcome" tabIndex={-1}>
        <p className="eyebrow">Your code. On your machine.</p><h1>Follow the change.</h1>
        <p className="intro">Inspect saved changes across your local repositories, with clear scopes and source evidence.</p>
        <section className="panel connection" aria-labelledby="connection-heading">
          <h2 id="connection-heading">{phase === 'checking' ? 'Connecting to CodeTrace' : phase === 'offline' ? 'Local service unavailable' : 'Connect your local session'}</h2>
          {phase === 'checking' && <p role="status">Checking service and browser session…</p>}
          {phase === 'offline' && <><p role="alert" className="notice error">{message}</p><button className="primary" onClick={() => setAttempt(value => value + 1)}>Retry connection</button></>}
          {phase === 'signedOut' && <><p>Paste the token from the <code>access.token</code> file in your service data directory. Its location is printed in the service terminal.</p>
            <form onSubmit={signIn}><label>Local access token<input name="token" type="password" autoComplete="off" required maxLength={256} disabled={signingIn} /></label>
              {message && <p className="notice error" role="alert">{message}</p>}
              <button type="submit" className="primary" disabled={signingIn}>{signingIn ? 'Connecting…' : 'Connect'}</button></form>
            <p className="footnote">The token is exchanged for a private session cookie. It is never saved in browser storage.</p></>}
        </section>
        <div className="welcome-notes"><span>Loopback service</span><span>No model required</span><span>Explicit repository access</span></div>
      </main>}
    <footer className="app-footer"><a href="/assets/third-party-licenses.txt">Third-party licenses</a></footer>
  </>;
}

function Workspace({ api, onError, onSignOut }: { api: ApiClient; onError: (error: unknown) => void; onSignOut: () => void }) {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [active, setActive] = useState<Repository | null>(null);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState<Status | null>(null);
  const [registering, setRegistering] = useState(false);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [removing, setRemoving] = useState(false);
  const [tab, setTab] = useState<'changes' | 'reviews' | 'index' | 'provenance' | 'evaluations'>('changes');
  const [reviewDraft, setReviewDraft] = useState<ReviewCreate | null>(null);
  const [reviewId, setReviewId] = useState<string | null>(null);
  const removal = useRef<HTMLDialogElement>(null);
  const loadEpoch = useRef(0);

  const load = useCallback(async () => {
    const epoch = ++loadEpoch.current;
    const requested = reviewIdFromHash();
    if (requested) setReviewId(null);
    const [page, selected, service] = await Promise.all([api.repositories(), api.active(), api.status()]);
    if (epoch !== loadEpoch.current) return;
    setRepositories(page.items); setTotal(page.total); setStatus(service);
    if (requested) {
      const job = await api.job(requested);
      const root = page.items.find(item => item.id === job.repository_id) ?? await api.detail(job.repository_id);
      if (epoch !== loadEpoch.current) return;
      setActive(root); setReviewId(job.id); setTab('reviews'); setRegistering(false);
    } else { setActive(selected.repository); setReviewId(null); }
  }, [api]);

  const perform = useCallback(async (action: () => Promise<void>) => {
    setBusy(true); setError('');
    try { await action(); }
    catch (failure) { setError(errorText(failure)); onError(failure); }
    finally { setBusy(false); }
  }, [onError]);

  useEffect(() => { void perform(load); }, [perform, load]);
  useEffect(() => {
    const change = () => { if (reviewIdFromHash()) void perform(load); };
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, [perform, load]);

  function openReview(id: string) {
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) {
      setError('Enter a valid review UUID.'); return;
    }
    const hash = `#review=${id}`;
    if (window.location.hash === hash) { setReviewId(id); setTab('reviews'); }
    else window.location.hash = hash;
  }

  async function remove() {
    if (!active) return;
    setRemoving(true);
    await perform(async () => { await api.remove(active.id); window.history.replaceState(null, '', window.location.pathname); setReviewId(null); removal.current?.close(); setActive(null); await load(); });
    setRemoving(false);
  }

  return <main id="main" className="app-layout" tabIndex={-1}>
    <aside className="sidebar" aria-label="Repository navigation">
      <div className="section-heading"><h2>Repositories</h2><span className="badge">{total}</span></div>
      <button className="primary add-repository" onClick={() => setRegistering(true)} disabled={busy}>Register repository</button>
      <nav aria-label="Registered repositories">{repositories.map(repository => <button key={repository.id}
        className={`repository-button ${active?.id === repository.id ? 'selected' : ''}`} disabled={busy}
        aria-current={active?.id === repository.id ? 'true' : undefined}
        onClick={() => void perform(async () => { const selected = await api.select(repository.id); window.history.replaceState(null, '', window.location.pathname); setReviewId(null); setReviewDraft(null); setActive(selected.repository); setRegistering(false); if (tab === 'evaluations') setTab('changes'); })}>
        <span className="repo-avatar">{repository.name.slice(0, 1).toUpperCase()}</span><span><strong>{repository.name}</strong><small>{repository.root}</small></span>
      </button>)}</nav>
      {!repositories.length && !busy && <p className="empty">Register a trusted Git root to get started.</p>}
      {repositories.length < total && <button disabled={busy} onClick={() => void perform(async () => {
        const page = await api.repositories(repositories.length);
        setRepositories(items => [...items, ...page.items]); setTotal(page.total);
      })}>Load more repositories</button>}
      <button className="quiet sync" disabled={busy} onClick={() => void perform(load)}>Refresh repositories</button>
      <button aria-current={tab === 'evaluations' ? 'page' : undefined} disabled={busy} onClick={() => { setTab('evaluations'); setRegistering(false); }}>Evaluations</button>
      <div className="service-summary"><p className="eyebrow">Local service</p><p>{status ? `API ${status.api_version} · v${status.service_version}` : 'Checking…'}</p>
        <p className="muted">{status ? `Database ready · schema ${status.schema_version}` : 'Status unavailable'}</p>
        <p className="muted">Model selected per run</p>
        <button className="quiet" disabled={busy} onClick={() => void perform(async () => { await api.signOut(); onSignOut(); })}>Sign out</button></div>
    </aside>
    <div className="main-content">
      {error && <p className="notice error" role="alert">{error} <button disabled={busy} onClick={() => void perform(load)}>Retry</button></p>}
      {busy && <p role="status" className="operation-status">Updating repository workspace…</p>}
      {registering ? <Registration api={api} onError={onError} onCancel={() => setRegistering(false)} onRegistered={async repository => {
        window.history.replaceState(null, '', window.location.pathname); setReviewId(null); setReviewDraft(null); setActive(repository); setTab('changes'); setRegistering(false); await perform(load);
      }} /> : tab === 'evaluations' ? status?.capabilities.includes('evaluation_comparison') ? <EvaluationWorkspace api={api} onError={onError} /> : <p className="notice">Evaluation controls require backend 0.17.0 or later. Upgrade and restart the service.</p> : active ? <>
        <nav className="workspace-tabs" aria-label="Repository pages"><button aria-current={tab === 'changes' ? 'page' : undefined} onClick={() => setTab('changes')}>Changes</button>
          <button aria-current={tab === 'reviews' ? 'page' : undefined} onClick={() => setTab('reviews')}>Reviews</button>
          <button aria-current={tab === 'index' ? 'page' : undefined} onClick={() => setTab('index')}>Index</button><button aria-current={tab === 'provenance' ? 'page' : undefined} onClick={() => setTab('provenance')}>Provenance</button></nav>
        {tab === 'changes' ? <ChangesView key={active.id} api={api} repository={active} onError={onError} onRemove={() => removal.current?.showModal()}
          onReview={payload => { setReviewDraft(payload); setTab('reviews'); }} /> : tab === 'provenance' ? <ProvenancePanel key={active.id} api={api} repository={active} onError={onError} /> : tab === 'index' ?
          <IndexPanel key={active.id} api={api} repository={active} onError={onError} /> : <ReviewWorkspace key={active.id} api={api} repository={active} draft={reviewDraft} jobId={reviewId} onDeleted={() => { setReviewId(null); window.history.replaceState(null, '', window.location.pathname); }} onOpenJob={openReview} onError={onError} />}
      </> :
        !busy && <section className="empty-workspace"><p className="eyebrow">Ready when you are</p><h1>A clear view of your changes.</h1>
          <p>Register a trusted local repository or choose one from the sidebar.</p>
          <button className="primary" onClick={() => setRegistering(true)}>Add your first repository</button>
          <p className="footnote">Staged and unstaged scopes stay separate. Untracked source is read only when selected.</p></section>}
    </div>
    <dialog ref={removal} aria-labelledby="remove-heading" onCancel={event => { if (removing) event.preventDefault(); }}>
      <h2 id="remove-heading">Remove {active?.name}?</h2><p>This removes the registration, its stored review jobs/findings and index metadata/jobs, and clears its active selection. Repository files and Git state stay on disk.</p>
      <p>Existing database backups may retain registration metadata.</p>
      <div className="actions"><button disabled={removing} onClick={() => removal.current?.close()}>Cancel</button>
        <button className="destructive" disabled={removing} onClick={() => void remove()}>{removing ? 'Removing…' : 'Remove registration'}</button></div>
      {error && <p role="alert" className="notice error">{error}</p>}
    </dialog>
  </main>;
}
