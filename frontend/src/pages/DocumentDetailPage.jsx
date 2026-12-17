import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchChunks, fetchDocument, reprocessDocument } from '../lib/api.js';
import { hasPermission, useMe } from '../lib/auth.js';
import { formatBytes, formatUtc } from '../lib/format.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { JobProgress, StatusBadge } from '../components/StatusBadge.jsx';

const ACTIVE = new Set(['queued', 'processing']);

function Fact({ label, children }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm">{children}</dd>
    </div>
  );
}

function ReprocessForm({ id }) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState('');
  const run = useMutation({
    mutationFn: () => reprocessDocument(id, reason),
    onSuccess: () => {
      setReason('');
      queryClient.invalidateQueries({ queryKey: ['document', id] });
    },
  });
  return (
    <form
      className="flex items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        run.mutate();
      }}
    >
      <label className="text-sm">
        Reason for reprocessing
        <input
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          minLength={3}
          required
          className="mt-1 block w-64 rounded-md border border-slate-300 px-2 py-1.5 text-sm"
        />
      </label>
      <button
        type="submit"
        disabled={run.isPending}
        className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
      >
        Reprocess
      </button>
      {run.isError && <span className="text-sm text-red-700">{run.error.message}</span>}
    </form>
  );
}

function Chunks({ id }) {
  const chunks = useQuery({
    queryKey: ['chunks', id],
    queryFn: ({ signal }) => fetchChunks(id, { signal }),
  });
  if (chunks.isPending) return <LoadingState label="Loading passages…" />;
  if (chunks.isError) return <ErrorState error={chunks.error} onRetry={() => chunks.refetch()} />;
  if (chunks.data.chunks.length === 0)
    return <EmptyState title="No passages" message="Nothing has been indexed yet." />;
  return (
    <ol className="space-y-3">
      {chunks.data.chunks.map((c) => (
        <li key={c._id} className="rounded-lg border border-slate-200 bg-white p-3">
          <p className="text-xs text-slate-500">
            #{c.position} · {c.kind} · page {c.page_start}
            {c.page_end !== c.page_start && `–${c.page_end}`} · {c.token_count} tokens
            {c.section_path.length > 0 && ` · ${c.section_path.join(' › ')}`}
          </p>
          <pre className="mt-1 font-sans text-sm whitespace-pre-wrap text-slate-800">{c.text}</pre>
        </li>
      ))}
    </ol>
  );
}

export function DocumentDetailPage() {
  const { id } = useParams();
  const { data: user } = useMe();
  const query = useQuery({
    queryKey: ['document', id],
    queryFn: ({ signal }) => fetchDocument(id, { signal }),
    refetchInterval: (q) => (ACTIVE.has(q.state.data?.document?.status) ? 2000 : false),
  });

  if (query.isPending) return <LoadingState label="Loading document…" />;
  if (query.isError)
    return (
      <ErrorState
        title="Could not load the document"
        error={query.error}
        onRetry={() => query.refetch()}
      />
    );

  const d = query.data.document;
  return (
    <>
      <p className="mb-2 text-sm">
        <Link to="/documents" className="text-blue-800 hover:underline">
          ← Documents
        </Link>
      </p>
      <PageHeader
        title={d.title}
        description={`${d.filename} · ${d.doc_type}`}
        actions={
          <a
            href={`/api/documents/${d.id}/file`}
            target="_blank"
            rel="noreferrer"
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
          >
            Open original
          </a>
        }
      />
      <section className="mb-6 rounded-lg border border-slate-200 bg-white p-4">
        <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <Fact label="Status">
            <StatusBadge status={d.status} />
            <JobProgress job={d.job} />
          </Fact>
          <Fact label="Version">
            v{d.version} {d.is_current ? '(current)' : d.superseded_by ? '(superseded)' : ''}
          </Fact>
          <Fact label="Pages">
            {d.page_count ?? '—'}
            {d.page_numbers_estimated && ' (estimated)'}
          </Fact>
          <Fact label="Passages">{d.chunk_count ?? '—'}</Fact>
          <Fact label="Size">{formatBytes(d.size)}</Fact>
          <Fact label="Uploaded">
            {formatUtc(d.uploaded_at)} by {d.uploaded_by}
          </Fact>
          <Fact label="Processed">{formatUtc(d.processed_at)}</Fact>
          <Fact label="SHA-256">
            <span className="font-mono text-xs break-all">{d.file_hash.slice(0, 16)}…</span>
          </Fact>
        </dl>
        {d.status === 'failed' && (
          <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
            Processing failed: {d.error}
          </p>
        )}
        {d.warnings.length > 0 && (
          <ul className="mt-4 space-y-1 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {d.warnings.map((w) => (
              <li key={w}>⚠ {w}</li>
            ))}
          </ul>
        )}
        {query.data.versions.length > 1 && (
          <div className="mt-4 text-sm">
            Versions:{' '}
            {query.data.versions.map((v) => (
              <Link
                key={v.id}
                to={`/documents/${v.id}`}
                className={`mr-2 ${v.id === d.id ? 'font-semibold' : 'text-blue-800 hover:underline'}`}
              >
                v{v.version}
                {v.is_current ? ' (current)' : ''}
              </Link>
            ))}
          </div>
        )}
        {hasPermission(user, 'document.upload') && !ACTIVE.has(d.status) && (
          <div className="mt-4">
            <ReprocessForm id={d.id} />
          </div>
        )}
      </section>
      <h2 className="mb-3 font-semibold">Indexed passages</h2>
      {d.status === 'ready' ? (
        <Chunks id={d.id} />
      ) : (
        <EmptyState title="Not indexed yet" message="Passages appear once processing finishes." />
      )}
    </>
  );
}
