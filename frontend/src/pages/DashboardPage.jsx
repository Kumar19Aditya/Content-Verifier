import { Link } from 'react-router';
import { motion } from 'motion/react';
import { useQuery } from '@tanstack/react-query';
import { CalendarClock, CircleCheck, FileStack, Mail, Scale, UserCheck } from 'lucide-react';
import { fetchDashboard } from '../lib/api.js';
import { useMe } from '../lib/auth.js';
import { daysUntil, deadlineLabel, deadlineTone } from '../lib/dates.js';
import { STATUS_LABELS } from '../lib/labels.js';
import { BarChart } from '../components/BarChart.jsx';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';

function Tile({ icon: Icon, label, value, hint, index }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.06 }}
      className={`card p-4 sm:p-5 ${index === 4 ? 'col-span-2 sm:col-span-1' : ''}`}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs text-slate-500 sm:text-sm">{label}</p>
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-50 text-brand-700">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </span>
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900 tabular-nums sm:text-3xl">
        {value}
      </p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </motion.div>
  );
}

function hours(h) {
  if (h === null) return null;
  return h < 1 ? Math.round(h * 60) / 60 : Math.round(h * 10) / 10;
}

export function DashboardPage() {
  const { data: user } = useMe();
  const query = useQuery({
    queryKey: ['dashboard'],
    queryFn: ({ signal }) => fetchDashboard({ signal }),
    refetchInterval: 60_000,
  });
  if (query.isPending) return <LoadingState label="Loading dashboard…" />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  const d = query.data;
  if (d.totals.questions === 0) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <EmptyState
          kind="chart"
          title="Nothing to show yet"
          message="The dashboard fills in once letters have been uploaded and split into questions."
        />
      </>
    );
  }
  const approvedPct = Math.round((d.totals.approved / d.totals.questions) * 100);
  return (
    <>
      <PageHeader
        eyebrow={`Welcome back${user ? `, ${user.name.split(' ')[0]}` : ''}`}
        title="Dashboard"
        description="Where every regulator question stands, what is due soon, and how long each stage takes."
      />
      <div className="mb-6 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5">
        <Tile index={0} icon={Mail} label="Letters" value={d.totals.letters} />
        <Tile index={1} icon={FileStack} label="Questions" value={d.totals.questions} />
        <Tile
          index={2}
          icon={CircleCheck}
          label="Approved"
          value={`${approvedPct}%`}
          hint={`${d.totals.approved} of ${d.totals.questions}`}
        />
        <Tile
          index={3}
          icon={Scale}
          label="Open serious contradictions"
          value={d.totals.open_serious_conflicts}
          hint="Block approval until resolved"
        />
        <Tile index={4} icon={UserCheck} label="Assigned to me" value={d.totals.assigned_to_me} />
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-5">
          <BarChart
            title="Questions by status"
            data={d.by_status.map((s) => ({
              label: STATUS_LABELS[s.status] ?? s.status,
              value: s.count,
              detail: `${s.count} question${s.count === 1 ? '' : 's'}`,
            }))}
          />
        </Card>
        <Card className="p-5">
          <BarChart
            title="Topic mix"
            data={d.by_topic.map((t) => ({
              label: t.label,
              value: t.count,
              detail: `${Math.round((t.count / d.totals.questions) * 100)}% of questions`,
            }))}
          />
        </Card>
        <Card className="p-5">
          <BarChart
            title="Median time in each stage"
            unit=" h"
            valueLabel="Median hours"
            data={d.stage_time.map((s) => ({
              label: STATUS_LABELS[s.status] ?? s.status,
              value: hours(s.median_hours),
              detail: s.n
                ? `median of ${s.n} completed stage${s.n === 1 ? '' : 's'}`
                : 'no data yet',
            }))}
          />
          <p className="mt-3 text-xs text-slate-500">
            From the audit trail of status changes. Stages still in progress are not counted.
          </p>
        </Card>
        <Card aria-label="Upcoming deadlines">
          <CardHeader
            title="Upcoming deadlines"
            icon={CalendarClock}
            description="Open questions due within 30 days or overdue."
          />
          {d.upcoming_deadlines.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">Nothing due in the next 30 days.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {d.upcoming_deadlines.map((q) => {
                const days = daysUntil(q.deadline);
                return (
                  <li key={q.id}>
                    <Link
                      to={`/questions/${q.id}`}
                      className="flex items-start gap-3 px-5 py-3 hover:bg-slate-50"
                    >
                      <Badge tone={deadlineTone(days)}>{deadlineLabel(days)}</Badge>
                      <span className="min-w-0 flex-1 text-sm">
                        <span className="font-medium text-slate-500">
                          {q.regulator} #{q.number}{' '}
                        </span>
                        <span className="line-clamp-1 text-slate-800">{q.text}</span>
                      </span>
                      <span className="text-xs text-slate-400">
                        {q.assignee_name ?? 'unassigned'}
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
