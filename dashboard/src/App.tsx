import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiClient, ApiError, errorText, type Repository, type Status } from './api';
import { ChangesView } from './ChangesView';
import { Registration } from './Registration';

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
      <span className="local-label">Local workspace</span><span className="topbar-note">Saved Python changes</span></header>
    {phase === 'ready' ? <Workspace api={api} onError={handleError} onSignOut={() => { setPhase('signedOut'); setMessage(''); }} /> :
      <main id="main" className="welcome">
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
  const removal = useRef<HTMLDialogElement>(null);

  const load = useCallback(async () => {
    const [page, selected, service] = await Promise.all([api.repositories(), api.active(), api.status()]);
    setRepositories(page.items); setTotal(page.total); setActive(selected.repository); setStatus(service);
  }, [api]);

  const perform = useCallback(async (action: () => Promise<void>) => {
    setBusy(true); setError('');
    try { await action(); }
    catch (failure) { setError(errorText(failure)); onError(failure); }
    finally { setBusy(false); }
  }, [onError]);

  useEffect(() => { void perform(load); }, [perform, load]);

  async function remove() {
    if (!active) return;
    setRemoving(true);
    await perform(async () => { await api.remove(active.id); removal.current?.close(); setActive(null); await load(); });
    setRemoving(false);
  }

  return <main id="main" className="app-layout">
    <aside className="sidebar" aria-label="Repository navigation">
      <div className="section-heading"><h2>Repositories</h2><span className="badge">{total}</span></div>
      <button className="primary add-repository" onClick={() => setRegistering(true)} disabled={busy}>Register repository</button>
      <nav aria-label="Registered repositories">{repositories.map(repository => <button key={repository.id}
        className={`repository-button ${active?.id === repository.id ? 'selected' : ''}`} disabled={busy}
        aria-current={active?.id === repository.id ? 'true' : undefined}
        onClick={() => void perform(async () => { const selected = await api.select(repository.id); setActive(selected.repository); setRegistering(false); })}>
        <span className="repo-avatar">{repository.name.slice(0, 1).toUpperCase()}</span><span><strong>{repository.name}</strong><small>{repository.root}</small></span>
      </button>)}</nav>
      {!repositories.length && !busy && <p className="empty">Register a trusted Git root to get started.</p>}
      {repositories.length < total && <button disabled={busy} onClick={() => void perform(async () => {
        const page = await api.repositories(repositories.length);
        setRepositories(items => [...items, ...page.items]); setTotal(page.total);
      })}>Load more repositories</button>}
      <button className="quiet sync" disabled={busy} onClick={() => void perform(load)}>Refresh repositories</button>
      <div className="service-summary"><p className="eyebrow">Local service</p><p>{status ? `API ${status.api_version} · v${status.service_version}` : 'Checking…'}</p>
        <p className="muted">{status ? `Database ready · schema ${status.schema_version}` : 'Status unavailable'}</p>
        <p className="muted">Model not configured</p>
        <button className="quiet" disabled={busy} onClick={() => void perform(async () => { await api.signOut(); onSignOut(); })}>Sign out</button></div>
    </aside>
    <div className="main-content">
      {error && <p className="notice error" role="alert">{error} <button disabled={busy} onClick={() => void perform(load)}>Retry</button></p>}
      {busy && <p role="status" className="operation-status">Updating repository workspace…</p>}
      {registering ? <Registration api={api} onError={onError} onCancel={() => setRegistering(false)} onRegistered={async repository => {
        setActive(repository); setRegistering(false); await perform(load);
      }} /> : active ? <ChangesView key={active.id} api={api} repository={active} onError={onError} onRemove={() => removal.current?.showModal()} /> :
        !busy && <section className="empty-workspace"><p className="eyebrow">Ready when you are</p><h1>A clear view of your changes.</h1>
          <p>Register a trusted local repository or choose one from the sidebar.</p>
          <button className="primary" onClick={() => setRegistering(true)}>Add your first repository</button>
          <p className="footnote">Staged and unstaged scopes stay separate. Untracked source is read only when selected.</p></section>}
    </div>
    <dialog ref={removal} aria-labelledby="remove-heading" onCancel={event => { if (removing) event.preventDefault(); }}>
      <h2 id="remove-heading">Remove {active?.name}?</h2><p>This removes the registration, its stored review jobs and findings, and clears its active selection. Repository files and Git state stay on disk.</p>
      <p>Existing database backups may retain registration metadata.</p>
      <div className="actions"><button disabled={removing} onClick={() => removal.current?.close()}>Cancel</button>
        <button className="destructive" disabled={removing} onClick={() => void remove()}>{removing ? 'Removing…' : 'Remove registration'}</button></div>
      {error && <p role="alert" className="notice error">{error}</p>}
    </dialog>
  </main>;
}
