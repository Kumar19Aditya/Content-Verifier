import { describe, expect, it, vi } from 'vitest';
import { ApiError, apiFetch } from '../src/lib/api.js';

describe('apiFetch', () => {
  it('turns the backend error shape into an ApiError', async () => {
    const body = {
      error: { code: 'not_found', message: 'Not Found', details: null, request_id: 'r1' },
    };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 404 })),
    );
    const error = await apiFetch('/api/x').catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: 'not_found', requestId: 'r1' });
  });

  it('sends JSON bodies', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"ok":true}')));
    await apiFetch('/api/y', { method: 'POST', body: { a: 1 } });
    expect(fetch).toHaveBeenCalledWith(
      '/api/y',
      expect.objectContaining({
        method: 'POST',
        body: '{"a":1}',
        headers: { 'Content-Type': 'application/json' },
      }),
    );
  });
});

describe('CSRF header', () => {
  it('is added to state-changing requests from the ha_csrf cookie, not to reads', async () => {
    document.cookie = 'ha_csrf=abc%20123; path=/';
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('{}')),
    );
    await apiFetch('/api/x', { method: 'POST', body: {} });
    await apiFetch('/api/x');
    expect(fetch.mock.calls[0][1].headers['X-CSRF-Token']).toBe('abc 123');
    expect(fetch.mock.calls[1][1].headers['X-CSRF-Token']).toBeUndefined();
    document.cookie = 'ha_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
  });
});
