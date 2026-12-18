import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { USERS, jsonResponse, renderAt, signedInAs } from './render.jsx';

const QUESTION = {
  id: 'q1',
  letter_id: 'l1',
  number: 1,
  regulator: 'FDA',
  text: 'Clarify the hepatotoxicity incidence.',
  topic: 'safety',
  status: 'drafting',
  assignee_id: 'e1',
  assignee_name: 'Erin Expert',
};

const DRAFT = {
  id: 'd2',
  version: 2,
  source: 'llm',
  model: 'openai/gpt-oss-120b',
  answer_status: 'answered',
  created_by: 'worker',
  created_at: '2026-12-18T10:00:00Z',
  content_hash: 'a'.repeat(64),
  missing_information: [],
  claims: [
    {
      id: 'c1',
      text: 'Grade 3 hepatotoxicity occurred in 6.1% of patients.',
      citations: [
        {
          chunk_id: 'doc:00003',
          quote: 'occurred in 6.1%',
          title: 'Summary of Clinical Safety',
          page: 1,
          document_id: 'doc',
        },
      ],
      check: { quote_ok: true, numbers_ok: true, problems: [] },
      support: { verdict: 'supported', note: null },
      status: 'supported',
    },
    {
      id: 'c2',
      text: 'It occurred in 9.9% of patients.',
      citations: [
        {
          chunk_id: 'doc:00003',
          quote: 'invented',
          title: 'Summary of Clinical Safety',
          page: 1,
          document_id: 'doc',
        },
      ],
      check: {
        quote_ok: false,
        numbers_ok: false,
        problems: ['The quote does not appear in doc:00003.'],
      },
      support: null,
      status: 'unsupported',
    },
  ],
};

function api(extra = {}) {
  return signedInAs(USERS.expert, {
    'GET /api/questions/q1': () => jsonResponse({ question: QUESTION }),
    'GET /api/questions/q1/evidence': () =>
      jsonResponse({ passages: [], precedents: [], weak: false, best_score: 1 }),
    'GET /api/questions/q1/drafts': () =>
      jsonResponse({
        drafts: [
          { id: 'd2', version: 2 },
          { id: 'd1', version: 1, source: 'llm', created_at: '2026-12-18T09:00:00Z' },
        ],
        latest: DRAFT,
        active_job: null,
      }),
    ...extra,
  });
}

describe('answer editor', () => {
  it('shows claims with check badges and problems', async () => {
    api();
    renderAt('/questions/q1');
    const answer = await screen.findByRole('region', { name: 'Answer' });
    expect(await within(answer).findByText('Supported')).toBeInTheDocument();
    expect(within(answer).getByText('Unsupported')).toBeInTheDocument();
    expect(within(answer).getByText(/quote does not appear/)).toBeInTheDocument();
    expect(within(answer).getByRole('button', { name: 'Ready for review' })).toBeInTheDocument();
  });

  it('saves an edited version', async () => {
    let body = null;
    api({
      'POST /api/questions/q1/drafts': (_u, init) => {
        body = JSON.parse(init.body);
        return jsonResponse({ draft: { ...DRAFT, id: 'd3', version: 3 } }, 201);
      },
    });
    renderAt('/questions/q1');
    const answer = await screen.findByRole('region', { name: 'Answer' });
    await userEvent.click(await within(answer).findByRole('button', { name: 'Edit' }));
    await userEvent.click(within(answer).getByLabelText('Remove claim 2'));
    await userEvent.click(within(answer).getByRole('button', { name: 'Save new version' }));
    expect(await screen.findByText(/Saved as version 3/)).toBeInTheDocument();
    expect(body.claims).toHaveLength(1);
    expect(body.claims[0].citations[0]).toEqual({
      chunk_id: 'doc:00003',
      quote: 'occurred in 6.1%',
    });
  });

  it('starts drafting when there is no draft', async () => {
    let called = false;
    api({
      'GET /api/questions/q1/drafts': () =>
        jsonResponse({ drafts: [], latest: null, active_job: null }),
      'POST /api/questions/q1/drafts/generate': () => {
        called = true;
        return jsonResponse({ job_id: 'j1' }, 202);
      },
    });
    renderAt('/questions/q1');
    await userEvent.click(await screen.findByRole('button', { name: 'Generate draft' }));
    expect(await screen.findByText(/Drafting started/)).toBeInTheDocument();
    expect(called).toBe(true);
  });
});
