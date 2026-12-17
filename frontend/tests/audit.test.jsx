import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { USERS, jsonResponse, renderAt, signedInAs } from './render.jsx';

const event = (seq, extra = {}) => ({
  seq,
  at: '2026-12-17T10:00:00.000Z',
  actor_id: 'a1',
  actor_email: 'admin@example.test',
  actor_role: 'admin',
  action: 'user.update',
  entity_type: 'user',
  entity_id: 'u9',
  old: { role: 'expert' },
  new: { role: 'approver' },
  reason: 'promotion',
  prev_hash: 'x',
  hash: 'y',
  ...extra,
});

describe('audit log page', () => {
  it('lists events with old and new values, and loads older pages', async () => {
    const fetchMock = signedInAs(USERS.admin, {
      'GET /api/audit': (url) =>
        url.includes('before_seq=2')
          ? jsonResponse({ events: [event(1, { action: 'user.create' })], next_before_seq: null })
          : jsonResponse({ events: [event(3), event(2)], next_before_seq: 2 }),
    });
    renderAt('/audit');
    const table = await screen.findByRole('table');
    expect(within(table).getAllByText('user.update')).toHaveLength(2);
    expect(within(table).getAllByText('{"role":"approver"}')).toHaveLength(2);
    expect(within(table).getAllByText('promotion')).toHaveLength(2);
    await userEvent.click(screen.getByRole('button', { name: 'Load older events' }));
    expect(await within(table).findByText('user.create')).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => url.includes('before_seq=2'))).toBe(true);
  });

  it('shows an intact chain after verification', async () => {
    signedInAs(USERS.admin, {
      'GET /api/audit': () => jsonResponse({ events: [event(1)], next_before_seq: null }),
      'GET /api/audit/verify': () =>
        jsonResponse({ ok: true, events_checked: 12, head_seq: 12, problems: [] }),
    });
    renderAt('/audit');
    await userEvent.click(await screen.findByRole('button', { name: 'Verify chain' }));
    expect(await screen.findByText('Chain intact: 12 events checked.')).toBeInTheDocument();
  });

  it('lists the problems when the chain is broken', async () => {
    signedInAs(USERS.admin, {
      'GET /api/audit': () => jsonResponse({ events: [event(1)], next_before_seq: null }),
      'GET /api/audit/verify': () =>
        jsonResponse({
          ok: false,
          events_checked: 5,
          head_seq: 5,
          problems: [{ seq: 3, problem: 'content changed: stored hash does not match' }],
        }),
    });
    renderAt('/audit');
    await userEvent.click(await screen.findByRole('button', { name: 'Verify chain' }));
    expect(await screen.findByText(/Chain broken: 1 problem/)).toBeInTheDocument();
    expect(screen.getByText(/Event 3: content changed/)).toBeInTheDocument();
  });

  it('tells other roles the page is not available and makes no request', async () => {
    const fetchMock = signedInAs(USERS.expert);
    renderAt('/audit');
    expect(await screen.findByText('Not available for your role')).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).startsWith('/api/audit'))).toBe(false);
  });

  it('shows an empty state when nothing matches', async () => {
    signedInAs(USERS.admin, {
      'GET /api/audit': () => jsonResponse({ events: [], next_before_seq: null }),
    });
    renderAt('/audit');
    expect(await screen.findByText('No audit events')).toBeInTheDocument();
  });
});
