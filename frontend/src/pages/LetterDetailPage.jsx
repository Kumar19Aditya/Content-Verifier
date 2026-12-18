import { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router';
import { AnimatePresence, motion } from 'motion/react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  CircleCheck,
  Download,
  ExternalLink,
  GitMerge,
  PenLine,
  Scissors,
  TriangleAlert,
  UserCheck,
} from 'lucide-react';
import {
  assignQuestion,
  editQuestion,
  fetchAssignees,
  fetchLetter,
  mergeQuestions,
  splitQuestion,
} from '../lib/api.js';
import { hasPermission, useMe } from '../lib/auth.js';
import { daysUntil, deadlineLabel, deadlineTone } from '../lib/dates.js';
import {
  LETTER_STATUS,
  STATUS_LABELS,
  STATUS_TONES,
  TOPIC_LABELS,
  TOPIC_TONES,
} from '../lib/labels.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { JobProgress } from '../components/StatusBadge.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';
import { Field, inputClass } from '../components/ui/Field.jsx';
import { useToast } from '../components/ui/toastContext.js';

const VERIFICATION = {
  exact: { label: 'Verbatim', tone: 'green', icon: CircleCheck },
  corrected: { label: 'Corrected to letter text', tone: 'blue', icon: CircleCheck },
  edited: { label: 'Edited by a person', tone: 'violet', icon: PenLine },
  not_found: { label: 'Not found in letter', tone: 'red', icon: TriangleAlert },
};

const normalize = (text) => text.replace(/\s+/g, ' ').trim();

/** Render a page's text with each question's span highlighted. */
function HighlightedPage({ page, questions, activeId, onPick }) {
  const text = normalize(page.text);
  const spans = [];
  for (const q of questions) {
    const at = text.indexOf(normalize(q.text));
    if (at >= 0) spans.push({ start: at, end: at + normalize(q.text).length, q });
  }
  spans.sort((a, b) => a.start - b.start);
  const parts = [];
  let cursor = 0;
  for (const span of spans) {
    if (span.start < cursor) continue;
    parts.push(text.slice(cursor, span.start));
    parts.push(
      <mark
        key={span.q.id}
        id={`mark-${span.q.id}`}
        onClick={() => onPick(span.q.id)}
        className={`cursor-pointer rounded px-0.5 transition-colors ${
          activeId === span.q.id
            ? 'bg-amber-300/80 text-slate-900'
            : 'bg-brand-100/70 text-slate-900 hover:bg-brand-200'
        }`}
      >
        <sup className="mr-0.5 font-bold text-brand-700">{span.q.number}</sup>
        {text.slice(span.start, span.end)}
      </mark>,
    );
    cursor = span.end;
  }
  parts.push(text.slice(cursor));
  return (
    <section aria-label={`Page ${page.number}`} className="relative">
      <p className="sticky top-0 z-10 mb-2 inline-block rounded-full bg-slate-900 px-2.5 py-0.5 text-[11px] font-semibold text-white">
        Page {page.number}
      </p>
      <p className="text-[13px] leading-relaxed whitespace-pre-wrap text-slate-700">{parts}</p>
    </section>
  );
}

function EditForm({ question, onDone }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [text, setText] = useState(question.text);
  const [topic, setTopic] = useState(question.topic);
  const [deadline, setDeadline] = useState(question.deadline ?? '');
  const [reason, setReason] = useState('');
  const save = useMutation({
    mutationFn: () =>
      editQuestion(question.id, {
        text: text !== question.text ? text : undefined,
        topic: topic !== question.topic ? topic : undefined,
        deadline: deadline && deadline !== question.deadline ? deadline : undefined,
        reason,
      }),
    onSuccess: () => {
      toast.show(`Question ${question.number} updated.`);
      queryClient.invalidateQueries({ queryKey: ['letter'] });
      onDone();
    },
  });
  return (
    <form
      className="mt-3 space-y-3 rounded-xl bg-slate-50 p-3"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <Field label="Question text">
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={4}
          className={inputClass}
        />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Topic">
          <select value={topic} onChange={(e) => setTopic(e.target.value)} className={inputClass}>
            {Object.entries(TOPIC_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Deadline">
          <input
            type="date"
            value={deadline}
            onChange={(e) => setDeadline(e.target.value)}
            className={inputClass}
          />
        </Field>
      </div>
      <Field label="Reason for the change">
        <input
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          required
          minLength={3}
          className={inputClass}
        />
      </Field>
      {save.isError && <p className="text-sm text-red-700">{save.error.message}</p>}
      <div className="flex gap-2">
        <Button type="submit" size="sm" loading={save.isPending}>
          Save
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function SplitForm({ question, onDone }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [parts, setParts] = useState(question.text.replace(/\.\s+/g, '.\n\n'));
  const [reason, setReason] = useState('');
  const run = useMutation({
    mutationFn: () =>
      splitQuestion(
        question.id,
        parts
          .split(/\n\s*\n/)
          .map((p) => p.trim())
          .filter(Boolean),
        reason,
      ),
    onSuccess: (data) => {
      toast.show(`Split into ${data.questions.length} questions.`);
      queryClient.invalidateQueries({ queryKey: ['letter'] });
      onDone();
    },
  });
  return (
    <form
      className="mt-3 space-y-3 rounded-xl bg-slate-50 p-3"
      onSubmit={(e) => {
        e.preventDefault();
        run.mutate();
      }}
    >
      <Field label="Parts" hint="(separate with a blank line; each must come from the text)">
        <textarea
          value={parts}
          onChange={(e) => setParts(e.target.value)}
          rows={5}
          className={inputClass}
        />
      </Field>
      <Field label="Reason">
        <input
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          required
          minLength={3}
          className={inputClass}
        />
      </Field>
      {run.isError && <p className="text-sm text-red-700">{run.error.message}</p>}
      <div className="flex gap-2">
        <Button type="submit" size="sm" icon={Scissors} loading={run.isPending}>
          Split
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function AssignSelect({ question, assignees }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const assign = useMutation({
    mutationFn: (id) => assignQuestion(question.id, id),
    onSuccess: (data) => {
      toast.show(`Question ${question.number} assigned to ${data.question.assignee_name}.`);
      queryClient.invalidateQueries({ queryKey: ['letter'] });
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  return (
    <label className="flex items-center gap-2 text-xs text-slate-500">
      <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
      <span className="sr-only">Assign question {question.number}</span>
      <select
        value={question.assignee_id ?? ''}
        onChange={(e) => e.target.value && assign.mutate(e.target.value)}
        disabled={assign.isPending}
        className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700"
        aria-label={`Assign question ${question.number}`}
      >
        <option value="">Assign to…</option>
        {assignees.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
          </option>
        ))}
      </select>
    </label>
  );
}

function QuestionCard({ q, canEdit, assignees, selected, onSelect, active, onActivate }) {
  const [mode, setMode] = useState(null);
  const verification = VERIFICATION[q.verification] ?? VERIFICATION.exact;
  const VIcon = verification.icon;
  const days = daysUntil(q.deadline);
  const editable = canEdit && ['new', 'assigned'].includes(q.status);
  return (
    <motion.li
      layout
      id={`q-${q.id}`}
      initial={{ opacity: 0, x: 12 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -12 }}
      onMouseEnter={() => onActivate(q.id)}
      className={`rounded-xl border bg-white p-4 transition-shadow ${
        active ? 'border-amber-300 shadow-md ring-2 ring-amber-100' : 'border-slate-200'
      }`}
    >
      <div className="flex items-start gap-3">
        {editable && (
          <input
            type="checkbox"
            checked={selected}
            onChange={() => onSelect(q.id)}
            className="mt-1 h-4 w-4 rounded border-slate-300 text-brand-600"
            aria-label={`Select question ${q.number} for merging`}
          />
        )}
        <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-slate-900 text-xs font-bold text-white">
          {q.number}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm leading-relaxed text-slate-800">{q.text}</p>
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <Badge tone={TOPIC_TONES[q.topic] ?? 'slate'}>{TOPIC_LABELS[q.topic] ?? q.topic}</Badge>
            <Badge tone={STATUS_TONES[q.status]}>{STATUS_LABELS[q.status] ?? q.status}</Badge>
            <Badge tone={verification.tone}>
              <VIcon className="h-3 w-3" aria-hidden="true" />
              {verification.label}
            </Badge>
            <span className="text-xs text-slate-400">p. {q.page}</span>
            {q.deadline && (
              <Badge tone={deadlineTone(days)}>
                {q.deadline} · {deadlineLabel(days)}
              </Badge>
            )}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {q.assignee_name && (
              <span className="text-xs text-slate-500">Assigned to {q.assignee_name}</span>
            )}
            {editable && assignees && <AssignSelect question={q} assignees={assignees} />}
            {editable && (
              <>
                <Button size="sm" variant="ghost" icon={PenLine} onClick={() => setMode('edit')}>
                  Edit
                </Button>
                <Button size="sm" variant="ghost" icon={Scissors} onClick={() => setMode('split')}>
                  Split
                </Button>
              </>
            )}
          </div>
          <AnimatePresence>
            {mode && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                exit={{ opacity: 0, height: 0 }}
              >
                {mode === 'edit' ? (
                  <EditForm question={q} onDone={() => setMode(null)} />
                ) : (
                  <SplitForm question={q} onDone={() => setMode(null)} />
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </motion.li>
  );
}

export function LetterDetailPage() {
  const { id } = useParams();
  const { data: user } = useMe();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [selected, setSelected] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [mergeReason, setMergeReason] = useState('');
  const canEdit = hasPermission(user, 'question.edit');
  const canAssign = hasPermission(user, 'question.assign');
  const query = useQuery({
    queryKey: ['letter', id],
    queryFn: ({ signal }) => fetchLetter(id, { signal }),
    refetchInterval: (q) =>
      ['queued', 'splitting'].includes(q.state.data?.letter?.status) ? 2500 : false,
  });
  const assignees = useQuery({
    queryKey: ['assignees'],
    queryFn: ({ signal }) => fetchAssignees({ signal }),
    enabled: canAssign,
  });
  const merge = useMutation({
    mutationFn: () => mergeQuestions(selected, mergeReason),
    onSuccess: () => {
      toast.show(`Merged ${selected.length} questions.`);
      setSelected([]);
      setMergeReason('');
      queryClient.invalidateQueries({ queryKey: ['letter'] });
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  const pick = (qid) => {
    setActiveId(qid);
    document.getElementById(`q-${qid}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };
  const questions = useMemo(() => query.data?.questions ?? [], [query.data]);

  if (query.isPending) return <LoadingState label="Loading letter…" />;
  if (query.isError)
    return (
      <ErrorState
        title="Could not load the letter"
        error={query.error}
        onRetry={() => query.refetch()}
      />
    );

  const { letter, pages } = query.data;
  const status = LETTER_STATUS[letter.status] ?? LETTER_STATUS.queued;
  const stats = letter.split_stats;
  return (
    <>
      <Link
        to="/letters"
        className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-brand-700"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Letters
      </Link>
      <PageHeader
        eyebrow={`${letter.regulator} · ${letter.country}`}
        title={letter.title}
        description={`Received ${letter.received_date ?? '—'} · response due ${letter.deadline ?? '—'}`}
        actions={
          <div className="flex items-center gap-2">
            <Badge tone={status.tone} dot>
              {status.label}
            </Badge>
            {hasPermission(user, 'letter.export') && (
              <a
                href={`/api/letters/${letter.id}/export.docx`}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-brand-600 px-3 text-sm font-medium text-white hover:bg-brand-700"
              >
                <Download className="h-4 w-4" aria-hidden="true" /> Export approved answers
              </a>
            )}
            <a
              href={`/api/letters/${letter.id}/file`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm hover:bg-slate-50"
            >
              <ExternalLink className="h-4 w-4" aria-hidden="true" /> Original
            </a>
          </div>
        }
      />
      <JobProgress job={letter.job} />
      {letter.status === 'failed' && (
        <p role="alert" className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          Splitting failed: {letter.error}
        </p>
      )}
      {stats && (
        <div className="mb-5 grid gap-3 sm:grid-cols-4">
          {[
            ['Questions', stats.questions, 'text-slate-900'],
            ['Verbatim in letter', stats.exact, 'text-emerald-700'],
            ['Corrected to letter text', stats.corrected, 'text-brand-700'],
            [
              'Not found — check',
              stats.not_found,
              stats.not_found ? 'text-red-700' : 'text-slate-400',
            ],
          ].map(([label, value, tone], i) => (
            <motion.div
              key={label}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
              className="card px-4 py-3"
            >
              <p className="text-xs text-slate-500">{label}</p>
              <p className={`text-2xl font-semibold tabular-nums ${tone}`}>{value}</p>
            </motion.div>
          ))}
        </div>
      )}
      <div className="grid gap-5 lg:grid-cols-2">
        <Card aria-label="Letter text" className="overflow-hidden">
          <CardHeader
            title="Letter"
            description="Highlighted passages are the extracted questions. Click one to find it."
          />
          <div className="max-h-[70vh] space-y-6 overflow-y-auto p-5">
            {pages.length === 0 ? (
              <p className="text-sm text-slate-500">The text appears once the letter is split.</p>
            ) : (
              pages.map((page) => (
                <HighlightedPage
                  key={page.number}
                  page={page}
                  questions={questions}
                  activeId={activeId}
                  onPick={pick}
                />
              ))
            )}
          </div>
        </Card>
        <div>
          <AnimatePresence>
            {selected.length >= 2 && (
              <motion.form
                initial={{ opacity: 0, y: -8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                onSubmit={(e) => {
                  e.preventDefault();
                  merge.mutate();
                }}
                className="card mb-3 flex items-end gap-2 border-brand-200 bg-brand-50/60 p-3"
              >
                <Field label={`Merge ${selected.length} selected questions`} className="flex-1">
                  <input
                    value={mergeReason}
                    onChange={(e) => setMergeReason(e.target.value)}
                    placeholder="Reason"
                    required
                    minLength={3}
                    className={inputClass}
                  />
                </Field>
                <Button type="submit" icon={GitMerge} loading={merge.isPending}>
                  Merge
                </Button>
              </motion.form>
            )}
          </AnimatePresence>
          {questions.length === 0 ? (
            <EmptyState
              kind="questions"
              title={letter.status === 'split' ? 'No questions found' : 'Splitting…'}
              message={
                letter.status === 'split'
                  ? 'The model found no questions in this letter.'
                  : 'Questions appear here when the worker finishes.'
              }
            />
          ) : (
            <ol className="max-h-[78vh] space-y-3 overflow-y-auto pr-1" aria-label="Questions">
              <AnimatePresence initial={false}>
                {questions.map((q) => (
                  <QuestionCard
                    key={q.id}
                    q={q}
                    canEdit={canEdit}
                    assignees={canAssign ? assignees.data?.assignees : null}
                    selected={selected.includes(q.id)}
                    onSelect={(qid) =>
                      setSelected((all) =>
                        all.includes(qid) ? all.filter((x) => x !== qid) : [...all, qid],
                      )
                    }
                    active={activeId === q.id}
                    onActivate={setActiveId}
                  />
                ))}
              </AnimatePresence>
            </ol>
          )}
        </div>
      </div>
    </>
  );
}
