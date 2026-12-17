import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Cpu, Database, RefreshCw, Server } from 'lucide-react';
import { fetchLlmUsage, fetchReadiness } from '../lib/api.js';
import { formatUtc } from '../lib/format.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { ErrorState, LoadingState } from '../components/States.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';

function ReadyBadge({ ok }) {
  return (
    <Badge tone={ok ? 'green' : 'red'} dot pulse={ok}>
      {ok ? 'Ready' : 'Not ready'}
    </Badge>
  );
}

function Row({ label, value }) {
  return (
    <div className="flex justify-between gap-4 py-2 text-sm">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right font-mono text-[13px] text-slate-800">{value}</dd>
    </div>
  );
}

function CheckCard({ title, icon, check, children }) {
  return (
    <Card aria-label={title}>
      <CardHeader title={title} icon={icon} actions={<ReadyBadge ok={check.ok} />} />
      <dl className="divide-y divide-slate-100 px-5 py-2">{children}</dl>
      {check.error && (
        <p className="mx-5 mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {check.error}
        </p>
      )}
    </Card>
  );
}

function Meter({ label, used, limit }) {
  const pct = limit ? Math.min((used / limit) * 100, 100) : 0;
  const color = pct > 80 ? 'bg-red-500' : pct > 50 ? 'bg-amber-500' : 'bg-brand-500';
  return (
    <div>
      <div className="flex justify-between text-xs">
        <span className="text-slate-500">{label}</span>
        <span className="tabular-nums text-slate-700">
          {used.toLocaleString('en-US')} / {limit.toLocaleString('en-US')}
        </span>
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100">
        <motion.div
          className={`h-full rounded-full ${color}`}
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.8, ease: 'easeOut' }}
        />
      </div>
    </div>
  );
}

export function UsagePanel() {
  const usage = useQuery({
    queryKey: ['llmUsage'],
    queryFn: ({ signal }) => fetchLlmUsage({ signal }),
    refetchInterval: 15_000,
  });
  return (
    <Card aria-label="Groq usage" className="lg:col-span-2">
      <CardHeader
        title="Groq usage today"
        icon={Cpu}
        description="Shared by the API and the worker. Limits come from settings."
        actions={
          usage.data?.jobs_waiting_for_quota ? (
            <Badge tone="amber" dot>
              {usage.data.jobs_waiting_for_quota} job(s) waiting for quota
            </Badge>
          ) : null
        }
      />
      {usage.isPending ? (
        <LoadingState label="Loading usage…" rows={2} />
      ) : usage.isError ? (
        <div className="p-5">
          <ErrorState error={usage.error} onRetry={() => usage.refetch()} />
        </div>
      ) : (
        <div className="grid gap-5 p-5 md:grid-cols-2">
          {usage.data.models.map((m) => (
            <div key={m.model} className="rounded-xl border border-slate-100 bg-slate-50/60 p-4">
              <div className="mb-3 flex items-center justify-between">
                <p className="font-mono text-sm font-semibold text-slate-800">{m.model}</p>
                {m.blocked_until ? (
                  <Badge tone="red">Paused until {formatUtc(m.blocked_until)}</Badge>
                ) : (
                  <Badge tone="green">{m.today.requests_left} requests left</Badge>
                )}
              </div>
              <div className="space-y-3">
                <Meter
                  label="Requests today"
                  used={m.today.requests}
                  limit={m.limits.requests_per_day}
                />
                <Meter label="Tokens today" used={m.today.tokens} limit={m.limits.tokens_per_day} />
                <Meter
                  label="Tokens this minute"
                  used={m.this_minute.tokens}
                  limit={m.limits.tokens_per_minute}
                />
              </div>
              <p className="mt-3 text-xs text-slate-500">
                Resets {formatUtc(m.today.resets_at)} · {m.limits.requests_per_minute} requests/min
              </p>
            </div>
          ))}
          {!usage.data.api_key_configured && (
            <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 md:col-span-2">
              GROQ_API_KEY is not set in .env, so drafting and letter splitting cannot run.
            </p>
          )}
        </div>
      )}
    </Card>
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
        <p className="mb-4 flex items-center gap-2 text-sm text-slate-600">
          Overall: <ReadyBadge ok={query.data.status === 'ready'} />
        </p>
        <div className="grid gap-5 lg:grid-cols-2">
          <CheckCard title="MongoDB" icon={Database} check={mongodb}>
            <Row label="Database" value={mongodb.database} />
            <Row label="Replica set" value={mongodb.replica_set ?? '—'} />
            <Row label="Transactions" value={mongodb.transactions ? 'supported' : 'unavailable'} />
            <Row label="Version" value={mongodb.version ?? '—'} />
            <Row label="Latency" value={`${mongodb.latency_ms} ms`} />
          </CheckCard>
          <CheckCard title="Qdrant" icon={Server} check={qdrant}>
            <Row label="Version" value={qdrant.version ?? '—'} />
            {Object.entries(qdrant.collections ?? {}).map(([name, state]) => (
              <Row key={name} label={name} value={state} />
            ))}
            <Row label="Latency" value={`${qdrant.latency_ms} ms`} />
          </CheckCard>
          <UsagePanel />
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title="System status"
        description="Live readiness of this app's databases and the Groq quota. Refreshes every 15 seconds."
        actions={
          <Button
            variant="secondary"
            icon={RefreshCw}
            onClick={() => query.refetch()}
            loading={query.isFetching}
          >
            {query.isFetching ? 'Checking…' : 'Check now'}
          </Button>
        }
      />
      {content}
    </>
  );
}
