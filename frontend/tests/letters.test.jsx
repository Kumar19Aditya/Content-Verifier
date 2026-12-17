import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { USERS, jsonResponse, renderAt, signedInAs } from './render.jsx';

const PRODUCTS = { products: [{ id: 'p1', name: 'Examplinib' }] };

const question = (n, extra = {}) => ({
  id: `q${n}`,
  letter_id: 'l1',
  number: n,
  position: n - 1,
  text: `Provide the stability data number ${n}.`,
  page: 1,
  topic: 'quality',
  deadline: '2099-01-01',
  status: 'new',
  assignee_id: null,
  assignee_name: null,
  verification: 'exact',
  regulator: 'FDA',
  ...extra,
});

const LETTER = {
  letter: {
    id: 'l1',
    title: 'FDA Information Request',
    regulator: 'FDA',
    country: 'US',
    received_date: '2026-11-02',
    deadline: '2026-12-15',
    status: 'split',
    split_stats: { questions: 3, exact: 2, corrected: 0, not_found: 1 },
  },
  pages: [
    {
      number: 1,
      text: 'Intro. Provide the stability data number 1. Then Provide the stability data number 2.',
    },
  ],
  questions: [
    question(1),
    question(2),
    question(3, { text: 'Invented request.', verification: 'not_found' }),
  ],
};

describe('letters', () => {
  it('lists letters as cards with status and deadline', async () => {
    signedInAs(USERS.expert, {
      'GET /api/products': () => jsonResponse(PRODUCTS),
      'GET /api/letters': () =>
        jsonResponse({
          letters: [
            {
              ...LETTER.letter,
              question_count: 3,
              progress: { total: 3, approved: 1 },
            },
          ],
        }),
    });
    renderAt('/letters');
    const card = await screen.findByRole('link', { name: /FDA Information Request/ });
    expect(within(card).getByText('Ready for review')).toBeInTheDocument();
    expect(within(card).getByText('3 questions')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Upload a letter' })).not.toBeInTheDocument();
  });

  it('shows coordinators the upload form', async () => {
    signedInAs(USERS.coordinator, {
      'GET /api/products': () => jsonResponse(PRODUCTS),
      'GET /api/letters': () => jsonResponse({ letters: [] }),
    });
    renderAt('/letters');
    expect(await screen.findByRole('region', { name: 'Upload a letter' })).toBeInTheDocument();
  });

  it('highlights questions in the letter and flags text not found', async () => {
    signedInAs(USERS.coordinator, {
      'GET /api/letters/l1': () => jsonResponse(LETTER),
      'GET /api/questions/assignees': () =>
        jsonResponse({ assignees: [{ id: 'e1', name: 'Erin Expert' }] }),
    });
    renderAt('/letters/l1');
    const page = await screen.findByRole('region', { name: 'Page 1' });
    expect(page.querySelectorAll('mark')).toHaveLength(2);
    expect(screen.getByText('Not found in letter')).toBeInTheDocument();
    expect(screen.getAllByText('Verbatim')).toHaveLength(2);
    expect(screen.getByLabelText('Assign question 1')).toBeInTheDocument();
  });

  it('merges selected questions with a reason', async () => {
    let body = null;
    signedInAs(USERS.coordinator, {
      'GET /api/letters/l1': () => jsonResponse(LETTER),
      'GET /api/questions/assignees': () => jsonResponse({ assignees: [] }),
      'POST /api/questions/merge': (_url, init) => {
        body = JSON.parse(init.body);
        return jsonResponse({ question: question(9) }, 201);
      },
    });
    renderAt('/letters/l1');
    await userEvent.click(await screen.findByLabelText('Select question 1 for merging'));
    await userEvent.click(screen.getByLabelText('Select question 2 for merging'));
    await userEvent.type(await screen.findByPlaceholderText('Reason'), 'Same request');
    await userEvent.click(screen.getByRole('button', { name: 'Merge' }));
    await screen.findByText('Merged 2 questions.');
    expect(body).toEqual({ question_ids: ['q1', 'q2'], reason: 'Same request' });
  });

  it('does not offer editing to experts', async () => {
    signedInAs(USERS.expert, { 'GET /api/letters/l1': () => jsonResponse(LETTER) });
    renderAt('/letters/l1');
    await screen.findByRole('region', { name: 'Page 1' });
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Select question 1 for merging')).not.toBeInTheDocument();
  });
});
