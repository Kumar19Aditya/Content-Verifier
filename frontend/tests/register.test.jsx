import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { passwordScore } from '../src/lib/password.js';
import { USERS, jsonResponse, mockApi, renderAt, signedInAs, unauthorized } from './render.jsx';

describe('sign up', () => {
  it('scores passwords by length first', () => {
    expect(passwordScore('')).toBe(0);
    expect(passwordScore('short')).toBe(1);
    expect(passwordScore('twelve chars')).toBe(2);
    expect(passwordScore('Longer-Passw0rd-here')).toBe(4);
  });

  it('is reachable from sign in and submits a request', async () => {
    let body = null;
    mockApi({
      'GET /api/auth/me': unauthorized,
      'POST /api/auth/register': (_u, init) => {
        body = JSON.parse(init.body);
        return jsonResponse({ status: 'requested', message: 'Request received.' }, 202);
      },
    });
    renderAt('/login');
    await userEvent.click(await screen.findByRole('link', { name: 'Create an account' }));
    expect(await screen.findByRole('heading', { name: 'Create an account' })).toBeInTheDocument();
    const submit = screen.getByRole('button', { name: 'Request account' });
    expect(submit).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Full name'), 'New Person');
    await userEvent.type(screen.getByLabelText('Work email'), 'new@example.test');
    await userEvent.type(screen.getByLabelText('Password'), 'short');
    expect(screen.getByText(/Too short/)).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText('Password'));
    await userEvent.type(screen.getByLabelText('Password'), 'a-long-enough-password');
    await userEvent.type(screen.getByLabelText('Confirm password'), 'different-password!');
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument();
    expect(submit).toBeDisabled();
    await userEvent.clear(screen.getByLabelText('Confirm password'));
    await userEvent.type(screen.getByLabelText('Confirm password'), 'a-long-enough-password');
    await userEvent.click(submit);
    expect(await screen.findByRole('heading', { name: 'Request sent' })).toBeInTheDocument();
    expect(body).toEqual({
      name: 'New Person',
      email: 'new@example.test',
      password: 'a-long-enough-password',
    });
  });

  it('explains a pending account at sign in', async () => {
    mockApi({
      'GET /api/auth/me': unauthorized,
      'POST /api/auth/login': () =>
        jsonResponse(
          {
            error: {
              code: 'account_pending',
              message: 'Your account request is waiting for an administrator to approve it.',
              details: null,
              request_id: 'r',
            },
          },
          403,
        ),
    });
    renderAt('/login');
    await userEvent.type(await screen.findByLabelText('Email'), 'new@example.test');
    await userEvent.type(screen.getByLabelText('Password'), 'a-long-enough-password');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('waiting for an administrator');
  });

  it('lets an admin approve a request with a role', async () => {
    let patch = null;
    signedInAs(USERS.admin, {
      'GET /api/users': () =>
        jsonResponse({
          users: [
            {
              id: 'u9',
              name: 'New Person',
              email: 'new@example.test',
              role: 'expert',
              active: false,
              pending: true,
              requested_at: '2026-12-18T10:00:00Z',
            },
            {
              id: 'a1',
              name: 'Alex Admin',
              email: 'admin@example.test',
              role: 'admin',
              active: true,
              pending: false,
            },
          ],
        }),
      'PATCH /api/users/u9': (_u, init) => {
        patch = JSON.parse(init.body);
        return jsonResponse({ user: { id: 'u9', name: 'New Person' } });
      },
    });
    renderAt('/users');
    const requests = await screen.findByRole('region', { name: 'Access requests' });
    await userEvent.selectOptions(
      within(requests).getByLabelText('Role for New Person'),
      'approver',
    );
    await userEvent.click(within(requests).getByRole('button', { name: 'Approve' }));
    expect(await screen.findByText('New Person updated.')).toBeInTheDocument();
    expect(patch).toMatchObject({ active: true, role: 'approver' });
  });

  it('opens and closes the mobile menu', async () => {
    signedInAs(USERS.admin, {
      'GET /api/dashboard': () =>
        jsonResponse({
          totals: { questions: 0 },
          by_status: [],
          by_topic: [],
          upcoming_deadlines: [],
          stage_time: [],
        }),
    });
    renderAt('/');
    await userEvent.click(await screen.findByRole('button', { name: 'Open menu' }));
    const drawer = await screen.findByRole('dialog', { name: 'Navigation' });
    expect(within(drawer).getByRole('link', { name: 'Users' })).toBeInTheDocument();
    await userEvent.click(within(drawer).getByRole('button', { name: 'Close menu' }));
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Navigation' })).not.toBeInTheDocument(),
    );
  });
});
