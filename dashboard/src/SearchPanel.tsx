import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiClient, errorText, type IndexedSource, type SearchHit, type SearchPage } from './api';

export function SourceExcerpt({ source }: { source: IndexedSource }) {
  return <section aria-label="Checked source excerpt" className="source-result"><h3>{source.path}:{source.line_start}–{source.line_end}</h3>
    <p className="footnote">Saved source matched the indexed hash when read. Later edits require another check.</p>
    {source.truncated && <p className="notice">Excerpt truncated by the line or byte limit.</p>}
    <pre className="source-excerpt"><code>{source.lines.map(line => `${line.line}  ${line.text}`).join('\n')}</code></pre></section>;
}

export function SearchPanel({ api, repositoryId, onError }: { api: ApiClient; repositoryId: string; onError: (error: unknown) => void }) {
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState<SearchPage['kind']>('all');
  const [page, setPage] = useState<SearchPage | null>(null);
  const [source, setSource] = useState<IndexedSource | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const request = useRef<AbortController | null>(null);
  const sourceRequest = useRef<AbortController | null>(null);
  useEffect(() => () => { request.current?.abort(); sourceRequest.current?.abort(); }, []);
  async function search(event?: FormEvent, offset = 0) {
    event?.preventDefault(); const currentQuery = event ? query : page?.query ?? query, currentKind = event ? kind : page?.kind ?? kind; if (!currentQuery.trim()) return;
    request.current?.abort(); sourceRequest.current?.abort(); const controller = new AbortController(); request.current = controller;
    setLoading(true); setError(''); setSource(null);
    try { const value = await api.search(repositoryId, currentQuery.trim(), currentKind, offset, controller.signal); if (!controller.signal.aborted) setPage(value); }
    catch (failure) { if (!controller.signal.aborted) { setPage(null); setError(errorText(failure)); onError(failure); } }
    finally { if (!controller.signal.aborted) setLoading(false); }
  }
  async function open(hit: SearchHit) {
    if (!page?.generation_id || !hit.content_hash) return;
    sourceRequest.current?.abort(); const controller = new AbortController(); sourceRequest.current = controller;
    setSource(null); setError('');
    const start = hit.line_start ?? 1, end = Math.min(hit.line_end ?? 80, start + 79);
    try { const value = await api.indexedSource(repositoryId, page.generation_id, hit.path, hit.content_hash, start, end, controller.signal); if (!controller.signal.aborted) setSource(value); }
    catch (failure) { if (!controller.signal.aborted) { setError(errorText(failure)); onError(failure); } }
  }
  return <section className="panel index-search" aria-labelledby="search-heading"><h2 id="search-heading">Search indexed code</h2>
    <p>Find filenames, definitions and identifier terms. Comments and literal strings are excluded from identifier search. Opening an excerpt checks its current saved hash.</p>
    <form className="history-filters" onSubmit={event => void search(event)}><label>Search query<input required maxLength={200} value={query} onChange={event => setQuery(event.target.value)} /></label>
      <label>Search kind<select value={kind} onChange={event => setKind(event.target.value as SearchPage['kind'])}><option value="all">All metadata</option><option value="filename">Filenames</option><option value="symbol">Definitions</option><option value="lexical">Identifiers</option></select></label><button disabled={loading || !query.trim()}>Search index</button></form>
    {loading && <p role="status">Searching metadata…</p>}{error && <p role="alert" className="notice error">{error}</p>}
    {page && <><p>{page.total} result(s) for “{page.query}” · metadata freshness not checked.</p>
      {!page.items.length && <p>No matching metadata. Refresh the index if files or extractor versions changed.</p>}
      <ul className="search-hits">{page.items.map((hit, i) => <li key={`${hit.path}:${hit.kind}:${i}`}><strong>{hit.symbol ?? hit.path}</strong><p>{hit.path} · {hit.kind}{hit.line_start ? ` · lines ${hit.line_start}–${hit.line_end}` : ' · term positions are not indexed'}</p><p>{hit.reasons.join(' ')}</p>
        <button disabled={!hit.content_hash || !page.generation_id} onClick={() => void open(hit)}>Open checked source · {hit.path}</button></li>)}</ul>
      <div className="actions"><button disabled={loading || page.offset === 0} onClick={() => void search(undefined, Math.max(0, page.offset - 20))}>Previous search results</button><button disabled={loading || page.offset + page.items.length >= page.total} onClick={() => void search(undefined, page.offset + 20)}>Next search results</button></div>
      <details><summary>Search limitations</summary><ul>{page.limitations.map(value => <li key={value}>{value}</li>)}</ul></details></>}
    {source && <SourceExcerpt source={source} />}
  </section>;
}
