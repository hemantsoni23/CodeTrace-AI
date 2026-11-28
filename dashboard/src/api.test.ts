import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError } from './api';

afterEach(() => vi.unstubAllGlobals());

describe('same-origin API client', () => {
  it('keeps the token in the exchange body and sends memory-only CSRF on reads and writes', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(Response.json({ csrf_token: 'fixture-csrf', expires_in: 3600, authenticated: true }))
      .mockResolvedValueOnce(Response.json({ items: [], total: 0 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetcher);
    const api = new ApiClient();
    await api.signIn('fixture-token'); await api.repositories(); await api.signOut();
    expect(fetcher.mock.calls[0][0]).toBe('/api/v1/session');
    expect(fetcher.mock.calls[0][1].body).toBe('{"token":"fixture-token"}');
    for (const [, options] of fetcher.mock.calls) {
      expect(options.credentials).toBe('same-origin'); expect(options.cache).toBe('no-store');
      expect(options.redirect).toBe('error'); expect(options.headers.has('Authorization')).toBe(false);
    }
    expect(fetcher.mock.calls[1][1].headers.get('X-CSRF-Token')).toBe('fixture-csrf');
    expect(fetcher.mock.calls[2][1].headers.get('X-CSRF-Token')).toBe('fixture-csrf');
    expect(localStorage.length).toBe(0); expect(sessionStorage.length).toBe(0);
  });

  it('restores CSRF through the origin-checked POST after page reload', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ csrf_token: 'restored' }));
    vi.stubGlobal('fetch', fetcher);
    await new ApiClient().restore();
    expect(fetcher.mock.calls[0][0]).toBe('/api/v1/session/inspect');
    expect(fetcher.mock.calls[0][1].method).toBe('POST');
  });

  it('preserves stale-snapshot and session-expiry errors with request IDs', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ error: {
      code: 'SNAPSHOT_CHANGED', message: 'Refresh changes.', request_id: 'fixture-request',
    } }, { status: 409 })));
    await expect(new ApiClient().diff('id', 'staged', 'a'.repeat(64))).rejects.toMatchObject({
      code: 'SNAPSHOT_CHANGED', status: 409, requestId: 'fixture-request',
    });
  });

  it('encodes selected untracked paths without broadening the selection', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ files: [] }));
    vi.stubGlobal('fetch', fetcher);
    await new ApiClient().diff('id', 'untracked', null, 'space & name.py');
    const url = new URL(fetcher.mock.calls[0][0], 'http://127.0.0.1');
    expect(url.searchParams.getAll('path')).toEqual(['space & name.py']);
    expect(url.searchParams.has('snapshot_hash')).toBe(false);
  });

  it('reports unavailable services and rejects incompatible health versions', async () => {
    const fetcher = vi.fn().mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValueOnce(Response.json({ service: 'codetrace', status: 'ready', api_version: 2 }));
    vi.stubGlobal('fetch', fetcher);
    await expect(new ApiClient().health()).rejects.toMatchObject({ code: 'SERVICE_UNAVAILABLE' });
    await expect(new ApiClient().health()).rejects.toMatchObject({ code: 'API_VERSION_UNSUPPORTED' });
  });

  it('does not convert a cancelled selection into a service failure', async () => {
    const controller = new AbortController(); controller.abort();
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(controller.signal.reason));
    await expect(new ApiClient().detail('id', controller.signal)).rejects.not.toBeInstanceOf(ApiError);
  });
});
