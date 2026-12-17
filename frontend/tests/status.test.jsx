import { screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { jsonResponse, renderAt } from './render.jsx';

const readyBody = {
  status: 'ready',
  checks: {
    mongodb: {
      ok: true,
      database: 'ha_copilot',
      transactions: true,
      replica_set: 'rs0',
      version: '8.0.4',
      latency_ms: 4.2,
    },
    qdrant: {
      ok: true,
      version: '1.18.2',
      collections: {
        ha_copilot_dossier_chunks: 'present',
        ha_copilot_precedent_answers: 'present',
      },
      latency_ms: 9.1,
    },
  },
};

describe('system status page', () => {
  it('shows loading, then both databases when ready', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(readyBody)));
    renderAt('/status');
    expect(screen.getByRole('status')).toHaveTextContent('Checking databases');
    const mongo = await screen.findByRole('region', { name: 'MongoDB' });
    expect(within(mongo).getByText('supported')).toBeInTheDocument();
    expect(within(mongo).getByText('rs0')).toBeInTheDocument();
    const qdrant = screen.getByRole('region', { name: 'Qdrant' });
    expect(within(qdrant).getByText('ha_copilot_dossier_chunks')).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith('/health/ready', expect.any(Object));
  });

  it('shows not-ready details from a 503 response', async () => {
    const body = structuredClone(readyBody);
    body.status = 'not_ready';
    body.checks.qdrant = {
      ok: false,
      collections: {},
      error: 'ConnectError: connection refused',
      latency_ms: 2,
    };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(body, 503)));
    renderAt('/status');
    expect(await screen.findByText('ConnectError: connection refused')).toBeInTheDocument();
    expect(screen.getAllByText('Not ready').length).toBeGreaterThan(0);
  });

  it('shows an error state with retry when the backend is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    renderAt('/status');
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Cannot reach the backend');
    expect(within(alert).getByRole('button', { name: 'Try again' })).toBeInTheDocument();
  });
});
