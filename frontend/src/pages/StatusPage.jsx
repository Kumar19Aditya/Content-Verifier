import { useQuery } from '@tanstack/react-query';
import { fetchReadiness } from '../lib/api.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { ErrorState, LoadingState } from '../components/States.jsx';

function Badge({ ok }) {
  return (
    <span
      className={[
        'rounded-full px-2 py-0.5 text-xs font-semibold',
        ok ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800',
      ].join(' ')}
    >
      {ok ? 'Ready' : 'Not ready'}
    </span>
  );
}

function Row({ label, value }) {
  return (
    <div className="flex justify-between gap-4 py-1 text-sm">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right font-mono text-slate-800">{value}</dd>
    </div>
  );
}

function CheckCard({ title, check, children }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5" aria-label={title}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-semibold">{title}</h2>
        <Badge ok={check.ok} />
      </div>
      <dl className="divide-y divide-slate-100">{children}</dl>
      {check.error && <p className="mt-3 text-sm text-red-700">{check.error}</p>}
    </section>
  );
}

export function StatusPage() {
  const query = useQuery({
    queryKey: ['health', 'ready'],
    queryFn: ({ signal }) => fetchReadiness({ signal }),
    refetchInterval: 15_000,
  });

  let content;
  if (query.isPending) {
    content = <LoadingState label="Checking databases…" />;
  } else if (query.isError) {
    content = (
      <ErrorState
        title="Could not check the system"
        error={query.error}
        onRetry={() => query.refetch()}
      />
    );
  } else {
    const { mongodb, qdrant } = query.data.checks;
    content = (
      <>
        <p className="mb-4 text-sm">
          Overall: <Badge ok={query.data.status === 'ready'} />
        </p>
        <div className="grid gap-4 md:grid-cols-2">
          <CheckCard title="MongoDB" check={mongodb}>
            <Row label="Database" value={mongodb.database} />
            <Row label="Replica set" value={mongodb.replica_set ?? '—'} />
            <Row label="Transactions" value={mongodb.transactions ? 'supported' : 'unavailable'} />
            <Row label="Version" value={mongodb.version ?? '—'} />
            <Row label="Latency" value={`${mongodb.latency_ms} ms`} />
          </CheckCard>
          <CheckCard title="Qdrant" check={qdrant}>
            <Row label="Version" value={qdrant.version ?? '—'} />
            {Object.entries(qdrant.collections ?? {}).map(([name, state]) => (
              <Row key={name} label={name} value={state} />
            ))}
            <Row label="Latency" value={`${qdrant.latency_ms} ms`} />
          </CheckCard>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="System status"
        description="Live readiness of this app's databases. Refreshes every 15 seconds."
        actions={
          <button
            type="button"
            onClick={() => query.refetch()}
            disabled={query.isFetching}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
          >
            {query.isFetching ? 'Checking…' : 'Check now'}
          </button>
        }
      />
      {content}
    </>
  );
}
