import { useState } from 'react';
import { useInfiniteQuery, useMutation } from '@tanstack/react-query';
import { fetchAuditEvents, verifyAudit } from '../lib/api.js';
import { hasPermission, useMe } from '../lib/auth.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';

const ACTIONS = [
  '',
  'auth.login',
  'auth.login_failed',
  'auth.logout',
  'user.create',
  'user.update',
  'user.password_set',
  'document.upload',
  'document.processed',
  'letter.upload',
  'letter.split',
  'letter.export',
  'question.edit',
  'question.merge',
  'question.split',
  'question.status',
  'draft.create',
  'draft.checked',
  'signature.create',
  'comment.create',
  'conflict.detected',
  'conflict.resolve',
  'precedent.import',
];

function formatTime(iso) {
  const date = new Date(iso);
  return `${date.toISOString().slice(0, 19).replace('T', ' ')} UTC`;
}

function Value({ value }) {
  if (value === null || value === undefined) return <span className="text-slate-400">—</span>;
  return (
    <code className="block max-w-xs break-words whitespace-pre-wrap text-xs text-slate-700">
      {typeof value === 'string' ? value : JSON.stringify(value)}
    </code>
  );
}

function VerifyPanel() {
  const verify = useMutation({ mutationFn: verifyAudit });
  return (
    <div className="card mb-6 p-5">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="font-semibold">Hash chain</h2>
          <p className="text-sm text-slate-600">
            Each event stores the hash of the one before it, so any edit, deletion, or insertion
            breaks the chain.
          </p>
        </div>
        <button
          type="button"
          onClick={() => verify.mutate()}
          disabled={verify.isPending}
          className="inline-flex h-9 shrink-0 items-center gap-2 rounded-lg bg-slate-900 px-3.5 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-50"
        >
          {verify.isPending ? 'Verifying…' : 'Verify chain'}
        </button>
      </div>
      {verify.isError && <p className="mt-3 text-sm text-red-700">{verify.error.message}</p>}
      {verify.data && (
        <div
          role="status"
          className={[
            'mt-3 rounded-md px-3 py-2 text-sm',
            verify.data.ok ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800',
          ].join(' ')}
        >
          {verify.data.ok
            ? `Chain intact: ${verify.data.events_checked} events checked.`
            : `Chain broken: ${verify.data.problems.length} problem(s) found.`}
          {!verify.data.ok && (
            <ul className="mt-2 list-disc pl-5">
              {verify.data.problems.map((p, i) => (
                <li key={i}>
                  {p.seq !== null ? `Event ${p.seq}: ` : ''}
                  {p.problem}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export function AuditPage() {
  const { data: user } = useMe();
  const [action, setAction] = useState('');
  const allowed = hasPermission(user, 'audit.read');
  const query = useInfiniteQuery({
    queryKey: ['audit', action],
    queryFn: ({ pageParam, signal }) => fetchAuditEvents({ beforeSeq: pageParam, action, signal }),
    initialPageParam: null,
    getNextPageParam: (last) => last.next_before_seq ?? undefined,
    enabled: allowed,
  });

  if (!allowed) {
    return (
      <>
        <PageHeader title="Audit log" />
        <ErrorState
          title="Not available for your role"
          error={{ message: 'Only admins can read the audit log.' }}
        />
      </>
    );
  }

  const events = query.data?.pages.flatMap((page) => page.events) ?? [];

  let body;
  if (query.isPending) body = <LoadingState label="Loading audit events…" />;
  else if (query.isError)
    body = (
      <ErrorState
        title="Could not load the audit log"
        error={query.error}
        onRetry={() => query.refetch()}
      />
    );
  else if (events.length === 0)
    body = (
      <EmptyState
        title="No audit events"
        message={action ? 'No events match this filter.' : 'Nothing has been recorded yet.'}
      />
    );
  else
    body = (
      <>
        <div className="card overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-sm">
            <thead className="bg-slate-50/80 text-left text-xs font-semibold text-slate-500">
              <tr>
                <th className="px-3 py-2">#</th>
                <th className="px-3 py-2">When</th>
                <th className="px-3 py-2">Who</th>
                <th className="px-3 py-2">Action</th>
                <th className="px-3 py-2">Entity</th>
                <th className="px-3 py-2">Old</th>
                <th className="px-3 py-2">New</th>
                <th className="px-3 py-2">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 align-top">
              {events.map((e) => (
                <tr key={e.seq}>
                  <td className="px-3 py-2 font-mono text-xs text-slate-500">{e.seq}</td>
                  <td className="px-3 py-2 whitespace-nowrap text-xs">{formatTime(e.at)}</td>
                  <td className="px-3 py-2 text-xs">
                    {e.actor_email}
                    {e.actor_role && <span className="text-slate-500"> ({e.actor_role})</span>}
                  </td>
                  <td className="px-3 py-2 font-mono text-xs">{e.action}</td>
                  <td className="px-3 py-2 text-xs">
                    {e.entity_type}
                    {e.entity_id && (
                      <span className="block font-mono text-slate-500">{e.entity_id}</span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <Value value={e.old} />
                  </td>
                  <td className="px-3 py-2">
                    <Value value={e.new} />
                  </td>
                  <td className="px-3 py-2 text-xs">{e.reason ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {query.hasNextPage && (
          <button
            type="button"
            onClick={() => query.fetchNextPage()}
            disabled={query.isFetchingNextPage}
            className="mt-4 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
          >
            {query.isFetchingNextPage ? 'Loading…' : 'Load older events'}
          </button>
        )}
      </>
    );

  return (
    <>
      <PageHeader
        eyebrow="Compliance"
        title="Audit log"
        description="Every change to regulated data, newest first. Append-only."
        actions={
          <label className="text-sm text-slate-700">
            Action{' '}
            <select
              value={action}
              onChange={(e) => setAction(e.target.value)}
              className="ml-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
            >
              {ACTIONS.map((a) => (
                <option key={a} value={a}>
                  {a || 'All'}
                </option>
              ))}
            </select>
          </label>
        }
      />
      <VerifyPanel />
      {body}
    </>
  );
}
