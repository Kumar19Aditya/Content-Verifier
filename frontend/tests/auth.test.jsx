import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';
import { USERS, jsonResponse, mockApi, renderAt, unauthorized } from './render.jsx';

afterEach(() => {
  document.cookie = 'ha_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
});

describe('sign-in', () => {
  it('redirects to /login when not signed in', async () => {
    mockApi({ 'GET /api/auth/me': unauthorized });
    const { router } = renderAt('/letters');
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/login');
  });

  it('signs in and returns to the page the user wanted', async () => {
    let signedIn = false;
    const fetchMock = mockApi({
      'GET /api/auth/me': () =>
        signedIn ? jsonResponse({ user: USERS.expert, csrf_token: 't' }) : unauthorized(),
      'POST /api/auth/login': () => {
        signedIn = true;
        return jsonResponse({ user: USERS.expert, csrf_token: 't' });
      },
      'GET /api/products': () => jsonResponse({ products: [{ id: 'p1', name: 'Examplinib' }] }),
      'GET /api/letters': () => jsonResponse({ letters: [] }),
    });
    const { router } = renderAt('/letters');
    await userEvent.type(await screen.findByLabelText('Email'), 'expert@example.test');
    await userEvent.type(screen.getByLabelText('Password'), 'a-long-enough-password');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('heading', { name: 'Letters' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/letters');
    const loginCall = fetchMock.mock.calls.find(([url]) => url === '/api/auth/login');
    expect(JSON.parse(loginCall[1].body)).toEqual({
      email: 'expert@example.test',
      password: 'a-long-enough-password',
    });
  });

  it('shows the server message on a failed sign-in', async () => {
    mockApi({
      'GET /api/auth/me': unauthorized,
      'POST /api/auth/login': () =>
        jsonResponse(
          {
            error: {
              code: 'invalid_credentials',
              message: 'Email or password is incorrect.',
              details: null,
              request_id: 'r',
            },
          },
          401,
        ),
    });
    renderAt('/login');
    await userEvent.type(await screen.findByLabelText('Email'), 'x@example.test');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.');
  });

  it('signs out with the CSRF token and returns to the sign-in page', async () => {
    document.cookie = 'ha_csrf=csrf-123; path=/';
    let signedIn = true;
    const fetchMock = mockApi({
      'GET /api/auth/me': () =>
        signedIn ? jsonResponse({ user: USERS.expert, csrf_token: 'csrf-123' }) : unauthorized(),
      'POST /api/auth/logout': () => {
        signedIn = false;
        return jsonResponse({ status: 'signed_out' });
      },
    });
    renderAt('/');
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }));
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/auth/logout');
    expect(call[1].headers['X-CSRF-Token']).toBe('csrf-123');
  });

  it('goes to the sign-in page when a request returns 401 mid-session', async () => {
    let expired = false;
    mockApi({
      'GET /api/auth/me': () =>
        expired ? unauthorized() : jsonResponse({ user: USERS.admin, csrf_token: 't' }),
      'GET /api/audit': () => {
        expired = true;
        return unauthorized();
      },
    });
    renderAt('/audit');
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument(),
    );
  });
});
