import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { NAV_ITEMS } from '../src/lib/nav.js';
import { USERS, jsonResponse, renderAt, signedInAs } from './render.jsx';

describe('app shell', () => {
  it('shows every navigation item to an admin, and the data-use notice', async () => {
    signedInAs(USERS.admin);
    renderAt('/');
    const nav = await screen.findByRole('navigation', { name: 'Main' });
    for (const item of NAV_ITEMS) {
      expect(within(nav).getByRole('link', { name: item.label })).toBeInTheDocument();
    }
    expect(screen.getByText(/only public or synthetic documents/i)).toBeInTheDocument();
  });

  it('hides the audit log from roles without audit.read', async () => {
    signedInAs(USERS.expert);
    renderAt('/');
    const nav = await screen.findByRole('navigation', { name: 'Main' });
    expect(within(nav).queryByRole('link', { name: 'Audit log' })).not.toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Letters' })).toBeInTheDocument();
  });

  it('shows the signed-in user and role', async () => {
    signedInAs(USERS.expert);
    renderAt('/');
    expect(await screen.findByText('Erin Expert')).toBeInTheDocument();
    expect(screen.getByText('Expert')).toBeInTheDocument();
  });

  it('shows the dashboard empty state at /', async () => {
    signedInAs(USERS.admin, {
      'GET /api/dashboard': () =>
        jsonResponse({
          totals: {
            letters: 0,
            questions: 0,
            approved: 0,
            open_serious_conflicts: 0,
            assigned_to_me: 0,
          },
          by_status: [],
          by_topic: [],
          upcoming_deadlines: [],
          stage_time: [],
        }),
    });
    renderAt('/');
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByText('Nothing to show yet')).toBeInTheDocument();
  });

  it('navigates to Letters and marks the link active', async () => {
    signedInAs(USERS.admin, {
      'GET /api/products': () => jsonResponse({ products: [{ id: 'p1', name: 'Examplinib' }] }),
      'GET /api/letters': () => jsonResponse({ letters: [] }),
    });
    renderAt('/');
    await userEvent.click(await screen.findByRole('link', { name: 'Letters' }));
    expect(await screen.findByRole('heading', { name: 'Letters' })).toBeInTheDocument();
    expect(await screen.findByText('No letters yet')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Letters' })).toHaveAttribute('aria-current', 'page');
  });

  it('shows a not-found page for unknown paths', async () => {
    signedInAs(USERS.admin);
    renderAt('/no/such/page');
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
  });
});
