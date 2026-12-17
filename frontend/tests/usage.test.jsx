import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { USERS, jsonResponse, renderAt, signedInAs } from './render.jsx';

const model = (name, extra = {}) => ({
  model: name,
  limits: {
    requests_per_minute: 10,
    requests_per_day: 100,
    tokens_per_minute: 8000,
    tokens_per_day: 200000,
  },
  today: {
    requests: 12,
    tokens: 41000,
    requests_left: 88,
    tokens_left: 159000,
    resets_at: '2026-12-18T00:00:00Z',
  },
  this_minute: { requests: 1, tokens: 3000 },
  blocked_until: null,
  blocked_reason: null,
  ...extra,
});

const READY = {
  status: 'ready',
  checks: {
    mongodb: { ok: true, database: 'ha_copilot', transactions: true, latency_ms: 1 },
    qdrant: { ok: true, collections: {}, latency_ms: 1 },
  },
};

describe('Groq usage panel', () => {
  it('shows requests and tokens left per model, and paused models', async () => {
    signedInAs(USERS.expert, {
      'GET /health/ready': () => jsonResponse(READY),
      'GET /api/llm/usage': () =>
        jsonResponse({
          models: [
            model('openai/gpt-oss-20b'),
            model('openai/gpt-oss-120b', { blocked_until: '2026-12-18T00:00:00Z' }),
          ],
          jobs_waiting_for_quota: 2,
          api_key_configured: true,
        }),
    });
    renderAt('/status');
    const panel = await screen.findByRole('region', { name: 'Groq usage' });
    expect(await within(panel).findByText('88 requests left')).toBeInTheDocument();
    expect(within(panel).getAllByText('41,000 / 200,000')).toHaveLength(2);
    expect(within(panel).getByText(/Paused until/)).toBeInTheDocument();
    expect(within(panel).getByText('2 job(s) waiting for quota')).toBeInTheDocument();
    // The top bar shows the compact meter too.
    expect(screen.getByLabelText('Groq quota left today')).toBeInTheDocument();
  });
});
