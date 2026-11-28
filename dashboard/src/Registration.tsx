import { useState, type FormEvent } from 'react';
import { type ApiClient, errorText, type RepositoryDetail } from './api';

export function Registration({ api, onRegistered, onError, onCancel }: {
  api: ApiClient; onRegistered: (repository: RepositoryDetail) => Promise<void>;
  onError: (error: unknown) => void; onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      const repository = await api.register({
        root: String(form.get('root')).trim(), name: String(form.get('name')).trim() || null,
        trusted: form.get('trusted') === 'on', make_active: true,
        exclusions: String(form.get('exclusions')).split('\n').map(item => item.trim()).filter(Boolean),
        limits: { max_files: Number(form.get('max_files')), max_file_bytes: Number(form.get('max_file_bytes')),
          max_context_bytes: Number(form.get('max_context_bytes')) },
      });
      await onRegistered(repository);
    } catch (failure) { setError(errorText(failure)); onError(failure); }
    finally { setBusy(false); }
  }

  return <section className="panel registration" aria-labelledby="register-heading">
    <div className="section-heading"><div><p className="eyebrow">Repository access</p>
      <h2 id="register-heading">Register a local repository</h2></div>
      <button onClick={onCancel} disabled={busy}>Cancel</button></div>
    <p>Choose the absolute Git root you trust. CodeTrace reads saved changes; it does not execute repository code.</p>
    <form onSubmit={submit}>
      <fieldset disabled={busy}>
        <label>Repository root<input name="root" required maxLength={4096} placeholder="/Users/you/projects/example" autoFocus /></label>
        <label>Display name <span className="muted">(optional)</span><input name="name" maxLength={100} placeholder="Example project" /></label>
        <details><summary>Exclusions and collection limits</summary>
          <label>Additional exclusions <span className="muted">(one pattern per line)</span>
            <textarea name="exclusions" rows={3} placeholder="generated/**" /></label>
          <div className="form-grid">
            <label>Maximum files<input name="max_files" type="number" min={1} max={100} defaultValue={20} required /></label>
            <label>Bytes per file<input name="max_file_bytes" type="number" min={1024} max={2097152} defaultValue={524288} required /></label>
            <label>Context bytes<input name="max_context_bytes" type="number" min={1024} max={2097152} defaultValue={204800} required /></label>
          </div>
        </details>
        <label className="check"><input name="trusted" type="checkbox" required />
          I trust this repository and allow CodeTrace to read its Git metadata and saved source.</label>
        {error && <p role="alert" className="notice error">{error}</p>}
        <button className="primary" type="submit">{busy ? 'Registering…' : 'Register repository'}</button>
      </fieldset>
    </form>
  </section>;
}
