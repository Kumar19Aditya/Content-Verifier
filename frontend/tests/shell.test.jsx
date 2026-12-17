import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { NAV_ITEMS } from '../src/lib/nav.js';
import { renderAt } from './render.jsx';

describe('app shell', () => {
  it('shows every navigation item and the data-use notice', () => {
    renderAt('/');
    const nav = screen.getByRole('navigation', { name: 'Main' });
    for (const item of NAV_ITEMS) {
      expect(within(nav).getByRole('link', { name: item.label })).toBeInTheDocument();
    }
    expect(screen.getByText(/only public or synthetic documents/i)).toBeInTheDocument();
  });

  it('shows the dashboard empty state at /', () => {
    renderAt('/');
    expect(screen.getByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByText('Nothing to show yet')).toBeInTheDocument();
  });

  it('navigates to Letters and marks the link active', async () => {
    vi.stubGlobal('fetch', vi.fn());
    renderAt('/');
    await userEvent.click(screen.getByRole('link', { name: 'Letters' }));
    expect(screen.getByRole('heading', { name: 'Letters' })).toBeInTheDocument();
    expect(screen.getByText('No letters yet')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Letters' })).toHaveAttribute('aria-current', 'page');
  });

  it('shows a not-found page for unknown paths', () => {
    renderAt('/no/such/page');
    expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
  });
});
