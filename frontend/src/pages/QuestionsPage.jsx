import { useState } from 'react';
import { Link } from 'react-router';
import { motion } from 'motion/react';
import { useQuery } from '@tanstack/react-query';
import { CalendarClock } from 'lucide-react';
import { fetchQuestions } from '../lib/api.js';
import { useMe } from '../lib/auth.js';
import { daysUntil, deadlineLabel, deadlineTone } from '../lib/dates.js';
import { STATUS_LABELS, STATUS_TONES, TOPIC_LABELS, TOPIC_TONES } from '../lib/labels.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { Badge } from '../components/ui/Badge.jsx';

const FILTERS = ['', 'new', 'assigned', 'drafting', 'in_review', 'pending_approval', 'approved'];

export function QuestionsPage() {
  const { data: user } = useMe();
  const [status, setStatus] = useState('');
  const [topic, setTopic] = useState('');
  const [mine, setMine] = useState(user?.role === 'expert');
  const query = useQuery({
    queryKey: ['questions', status, topic, mine],
    queryFn: ({ signal }) => fetchQuestions({ status, topic, mine, signal }),
  });

  return (
    <>
      <PageHeader
        eyebrow="Work queue"
        title="Questions"
        description="Every question across all letters, with status, owner and deadline."
      />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        {FILTERS.map((value) => (
          <button
            key={value || 'all'}
            type="button"
            onClick={() => setStatus(value)}
            aria-pressed={status === value}
            className={`relative rounded-full px-3 py-1.5 text-sm font-medium transition ${
              status === value ? 'text-white' : 'text-slate-600 hover:bg-white'
            }`}
          >
            {status === value && (
              <motion.span
                layoutId="status-filter"
                className="absolute inset-0 rounded-full bg-slate-900"
                transition={{ type: 'spring', stiffness: 400, damping: 32 }}
              />
            )}
            <span className="relative">{value ? STATUS_LABELS[value] : 'All'}</span>
          </button>
        ))}
        <select
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          aria-label="Topic"
          className="ml-auto rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
        >
          <option value="">All topics</option>
          {Object.entries(TOPIC_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-1.5 text-sm text-slate-600">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />
          Assigned to me
        </label>
      </div>
      {query.isPending ? (
        <LoadingState label="Loading questions…" />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : query.data.questions.length === 0 ? (
        <EmptyState
          kind="questions"
          title="No questions yet"
          message="Questions appear after a letter has been split."
        />
      ) : (
        <div className="card overflow-hidden">
          <table className="min-w-full divide-y divide-slate-100 text-sm">
            <thead className="bg-slate-50/80 text-left text-xs font-semibold text-slate-500">
              <tr>
                <th className="px-4 py-3">Question</th>
                <th className="px-4 py-3">Topic</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Owner</th>
                <th className="px-4 py-3">Deadline</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {query.data.questions.map((q, i) => {
                const days = daysUntil(q.deadline);
                return (
                  <motion.tr
                    key={q.id}
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: Math.min(i * 0.02, 0.3) }}
                    className="align-top hover:bg-slate-50/70"
                  >
                    <td className="max-w-xl px-4 py-3">
                      <Link
                        to={`/questions/${q.id}`}
                        className="line-clamp-2 text-slate-800 hover:text-brand-700"
                      >
                        <span className="mr-1.5 font-semibold text-slate-400">
                          {q.regulator} #{q.number}
                        </span>
                        {q.text}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={TOPIC_TONES[q.topic] ?? 'slate'}>
                        {TOPIC_LABELS[q.topic] ?? q.topic}
                      </Badge>
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={STATUS_TONES[q.status]}>{STATUS_LABELS[q.status]}</Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{q.assignee_name ?? '—'}</td>
                    <td className="px-4 py-3">
                      {q.deadline ? (
                        <Badge tone={deadlineTone(days)}>
                          <CalendarClock className="h-3 w-3" aria-hidden="true" />
                          {deadlineLabel(days)}
                        </Badge>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                  </motion.tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
