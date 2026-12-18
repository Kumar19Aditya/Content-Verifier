import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { USERS, jsonResponse, renderAt, signedInAs } from './render.jsx';

const DATA = {
  totals: {
    letters: 13,
    questions: 180,
    approved: 9,
    open_serious_conflicts: 4,
    assigned_to_me: 2,
  },
  by_status: [
    { status: 'new', count: 150 },
    { status: 'approved', count: 9 },
  ],
  by_topic: [{ topic: 'safety', label: 'Safety', count: 80 }],
  upcoming_deadlines: [
    {
      id: 'q1',
      regulator: 'FDA',
      number: 3,
      text: 'Submit the QT report.',
      deadline: '2000-01-01',
      status: 'drafting',
      assignee_name: 'Erin Expert',
    },
  ],
  stage_time: [{ status: 'drafting', median_hours: 2.5, n: 4 }],
};

describe('dashboard', () => {
  it('shows tiles, charts with a table view, and deadlines', async () => {
    signedInAs(USERS.admin, { 'GET /api/dashboard': () => jsonResponse(DATA) });
    renderAt('/');
    expect(await screen.findByText('5%')).toBeInTheDocument();
    expect(screen.getByText('9 of 180')).toBeInTheDocument();
    const status = screen.getByRole('list', { name: 'Questions by status' });
    expect(within(status).getByLabelText('New: 150')).toBeInTheDocument();
    const figure = status.closest('figure');
    await userEvent.click(within(figure).getByRole('button', { name: 'Show table' }));
    expect(within(figure).getByRole('table')).toBeInTheDocument();
    expect(screen.getByLabelText('Drafting: 2.5 h')).toBeInTheDocument();
    const deadlines = screen.getByRole('region', { name: 'Upcoming deadlines' });
    expect(within(deadlines).getByText(/days overdue/)).toBeInTheDocument();
  });
});
