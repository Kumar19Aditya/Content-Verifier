import { QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { RouterProvider, createMemoryRouter } from 'react-router';
import { MotionConfig } from 'motion/react';
import { ToastProvider } from '../src/components/ui/Toast.jsx';
import { vi } from 'vitest';
import { createQueryClient } from '../src/lib/queryClient.js';
import { routes } from '../src/routes.jsx';

export function renderAt(path) {
  const queryClient = createQueryClient();
  queryClient.setDefaultOptions({ queries: { retry: false, staleTime: Infinity } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="always">
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </MotionConfig>
    </QueryClientProvider>,
  );
  return { ...view, router, queryClient };
}

export function jsonResponse(body, status = 200, headers = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  });
}

export const USERS = {
  admin: {
    id: 'a1',
    email: 'admin@example.test',
    name: 'Alex Admin',
    role: 'admin',
    active: true,
    permissions: ['audit.read', 'users.manage', 'workspace.read'],
  },
  coordinator: {
    id: 'c1',
    email: 'coordinator@example.test',
    name: 'Casey Coordinator',
    role: 'coordinator',
    active: true,
    permissions: [
      'document.upload',
      'letter.export',
      'letter.upload',
      'product.manage',
      'question.assign',
      'question.edit',
      'workspace.read',
    ],
  },
  expert: {
    id: 'e1',
    email: 'expert@example.test',
    name: 'Erin Expert',
    role: 'expert',
    active: true,
    permissions: ['comment.create', 'draft.edit', 'workspace.read'],
  },
};

export const unauthorized = () =>
  jsonResponse(
    { error: { code: 'unauthorized', message: 'Please sign in.', details: null, request_id: 'r' } },
    401,
  );

/**
 * Stub global fetch with a route table: keys are "METHOD /path" (path without query string),
 * values are functions (url, init) => Response. Unmatched requests return 404.
 */
export function mockApi(table) {
  const fetchMock = vi.fn(async (url, init = {}) => {
    const method = init.method ?? 'GET';
    const path = String(url).split('?')[0];
    const handler = table[`${method} ${path}`];
    if (!handler) return jsonResponse({ error: { code: 'not_found', message: 'nope' } }, 404);
    return handler(String(url), init);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

export function signedInAs(user, extra = {}) {
  return mockApi({ 'GET /api/auth/me': () => jsonResponse({ user, csrf_token: 'tok' }), ...extra });
}
