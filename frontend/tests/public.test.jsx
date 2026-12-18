import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { mockApi, renderAt, unauthorized } from './render.jsx';

describe('public pages', () => {
  it('sends a signed-out visitor at / to the welcome page', async () => {
    mockApi({ 'GET /api/auth/me': unauthorized });
    const { router } = renderAt('/');
    expect(
      await screen.findByRole('heading', { level: 1, name: /Answer health authority questions/ }),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/welcome');
    const top = screen.getByRole('banner');
    for (const name of ['Docs', 'Demo', 'Log in', 'Register']) {
      expect(within(top).getByRole('link', { name })).toBeInTheDocument();
    }
  });

  it('still asks for sign-in on other protected pages', async () => {
    mockApi({ 'GET /api/auth/me': unauthorized });
    const { router } = renderAt('/questions');
    await screen.findByRole('heading', { name: 'Sign in' });
    expect(router.state.location.pathname).toBe('/login');
  });

  it('docs can be searched', async () => {
    mockApi({ 'GET /api/auth/me': unauthorized });
    renderAt('/docs');
    expect(
      await screen.findByRole('heading', { name: 'How to use HA Question Copilot' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { name: 'Step 5: Resolve contradictions' }),
    ).toBeInTheDocument();
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search the guide' }), 'signature');
    expect(
      screen.getByRole('heading', { name: 'Step 6: Review, approve, and sign' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { name: 'Step 5: Resolve contradictions' }),
    ).not.toBeInTheDocument();
    await userEvent.clear(screen.getByRole('searchbox', { name: 'Search the guide' }));
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search the guide' }), 'zzzz');
    expect(screen.getByText(/Nothing matches/)).toBeInTheDocument();
  });

  it('demo steps can be chosen and stepped through', async () => {
    mockApi({ 'GET /api/auth/me': unauthorized });
    renderAt('/demo');
    const steps = await screen.findByRole('list', { name: 'Demo steps' });
    const current = () => within(steps).getByRole('button', { current: 'step' });
    expect(current()).toHaveTextContent('Add your documents');
    await userEvent.click(within(steps).getByRole('button', { name: /Catch contradictions/ }));
    expect(current()).toHaveTextContent('Catch contradictions');
    await userEvent.click(screen.getByRole('button', { name: 'Next step' }));
    expect(current()).toHaveTextContent('Review, approve, and sign');
    await userEvent.click(screen.getByRole('button', { name: 'Next step' }));
    await waitFor(() => expect(current()).toHaveTextContent('Add your documents'));
  });

  it('sign-in and sign-up link to each other and to the site', async () => {
    mockApi({ 'GET /api/auth/me': unauthorized });
    renderAt('/login');
    const site = await screen.findByRole('navigation', { name: 'Site' });
    expect(within(site).getByRole('link', { name: 'Docs' })).toHaveAttribute('href', '/docs');
    await userEvent.click(within(site).getByRole('link', { name: 'Register' }));
    expect(await screen.findByRole('heading', { name: 'Create an account' })).toBeInTheDocument();
    expect(
      within(screen.getByRole('navigation', { name: 'Site' })).getByRole('link', {
        name: 'Log in',
      }),
    ).toHaveAttribute('href', '/login');
  });
});
