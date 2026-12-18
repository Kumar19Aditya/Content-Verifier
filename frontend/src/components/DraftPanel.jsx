import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CircleCheck,
  CircleX,
  FilePlus2,
  PenLine,
  Plus,
  Send,
  Sparkles,
  Trash2,
  TriangleAlert,
} from 'lucide-react';
import {
  fetchDraft,
  fetchDrafts,
  generateDraft,
  saveDraft,
  transitionQuestion,
} from '../lib/api.js';
import { formatUtc } from '../lib/format.js';
import { Badge } from './ui/Badge.jsx';
import { Button } from './ui/Button.jsx';
import { Card, CardHeader } from './ui/Card.jsx';
import { inputClass } from './ui/Field.jsx';
import { useToast } from './ui/toastContext.js';
import { EmptyState, LoadingState } from './States.jsx';

const CLAIM = {
  supported: { label: 'Supported', tone: 'green', icon: CircleCheck },
  needs_review: { label: 'Needs review', tone: 'amber', icon: TriangleAlert },
  unsupported: { label: 'Unsupported', tone: 'red', icon: CircleX },
};

const STAGES = {
  queued: 'Waiting for the worker',
  searching: 'Searching the dossier',
  drafting: 'Drafting with gpt-oss-120b',
  checking: 'Checking claims',
  waiting_for_quota: 'Waiting for Groq quota',
};

function Claim({ claim, index, onOpen }) {
  const meta = CLAIM[claim.status] ?? CLAIM.needs_review;
  const Icon = meta.icon;
  const problems = [...(claim.check?.problems ?? [])];
  if (claim.support?.note) problems.push(claim.support.note);
  if (!claim.support && claim.check?.quote_ok) problems.push('Support check pending.');
  return (
    <motion.li
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.04 }}
      className="rounded-xl border border-slate-200 bg-white p-4"
    >
      <div className="flex items-start gap-3">
        <span className="mt-0.5 text-xs font-bold text-slate-400">{index + 1}</span>
        <div className="flex-1">
          <p className="text-sm leading-relaxed text-slate-800">{claim.text}</p>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <Badge tone={meta.tone}>
              <Icon className="h-3 w-3" aria-hidden="true" />
              {meta.label}
            </Badge>
            {claim.citations.map((c) => (
              <button
                key={`${c.chunk_id}-${c.quote}`}
                type="button"
                onClick={() => onOpen(c)}
                className="rounded-md bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-800 ring-1 ring-brand-100 transition hover:bg-brand-100"
                title={c.quote}
              >
                {c.title ?? c.chunk_id} · p. {c.page ?? '?'}
              </button>
            ))}
          </div>
          {problems.length > 0 && claim.status !== 'supported' && (
            <ul className="mt-2 space-y-0.5 text-xs text-slate-500">
              {problems.map((p) => (
                <li key={p}>• {p}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </motion.li>
  );
}

function Editor({ draft, questionId, onDone }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState(draft?.answer_status ?? 'answered');
  const [claims, setClaims] = useState(
    (draft?.claims ?? []).map((c) => ({
      text: c.text,
      citations: c.citations.map((x) => ({ chunk_id: x.chunk_id, quote: x.quote })),
    })),
  );
  const [missing, setMissing] = useState((draft?.missing_information ?? []).join('\n'));
  const save = useMutation({
    mutationFn: () =>
      saveDraft(questionId, {
        answer_status: status,
        claims: status === 'answered' ? claims : [],
        missing_information: missing.split('\n').filter((m) => m.trim()),
      }),
    onSuccess: (data) => {
      toast.show(`Saved as version ${data.draft.version}. Changed claims are rechecked.`);
      queryClient.invalidateQueries({ queryKey: ['drafts', questionId] });
      onDone();
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  const update = (i, fn) => setClaims((all) => all.map((c, j) => (j === i ? fn(c) : c)));
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
      className="space-y-4 p-5"
    >
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={status === 'insufficient_evidence'}
          onChange={(e) => setStatus(e.target.checked ? 'insufficient_evidence' : 'answered')}
        />
        The dossier does not contain enough evidence to answer
      </label>
      {status === 'answered' &&
        claims.map((claim, i) => (
          <div key={i} className="rounded-xl border border-slate-200 bg-slate-50/60 p-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-500">Claim {i + 1}</span>
              <button
                type="button"
                onClick={() => setClaims((all) => all.filter((_, j) => j !== i))}
                className="text-slate-400 hover:text-red-600"
                aria-label={`Remove claim ${i + 1}`}
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
            <textarea
              value={claim.text}
              onChange={(e) => update(i, (c) => ({ ...c, text: e.target.value }))}
              rows={2}
              aria-label={`Claim ${i + 1} text`}
              className={inputClass}
            />
            {claim.citations.map((cit, k) => (
              <div key={k} className="mt-2 grid gap-2 sm:grid-cols-[10rem_1fr]">
                <input
                  value={cit.chunk_id}
                  onChange={(e) =>
                    update(i, (c) => ({
                      ...c,
                      citations: c.citations.map((x, m) =>
                        m === k ? { ...x, chunk_id: e.target.value } : x,
                      ),
                    }))
                  }
                  aria-label={`Claim ${i + 1} citation ${k + 1} chunk`}
                  className={`${inputClass} font-mono text-xs`}
                />
                <input
                  value={cit.quote}
                  onChange={(e) =>
                    update(i, (c) => ({
                      ...c,
                      citations: c.citations.map((x, m) =>
                        m === k ? { ...x, quote: e.target.value } : x,
                      ),
                    }))
                  }
                  aria-label={`Claim ${i + 1} citation ${k + 1} quote`}
                  className={inputClass}
                />
              </div>
            ))}
          </div>
        ))}
      {status === 'answered' && (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          icon={Plus}
          onClick={() =>
            setClaims((all) => [
              ...all,
              {
                text: '',
                citations: [{ chunk_id: claims[0]?.citations[0]?.chunk_id ?? '', quote: '' }],
              },
            ])
          }
        >
          Add claim
        </Button>
      )}
      <label className="block text-sm font-medium text-slate-700">
        Missing information (one per line)
        <textarea
          value={missing}
          onChange={(e) => setMissing(e.target.value)}
          rows={2}
          className={inputClass}
        />
      </label>
      <div className="flex gap-2">
        <Button type="submit" loading={save.isPending}>
          Save new version
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

export function DraftPanel({ question, user, onOpenSource }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [versionId, setVersionId] = useState('');
  const isAssignee = user?.id === question.assignee_id;
  const drafts = useQuery({
    queryKey: ['drafts', question.id],
    queryFn: ({ signal }) => fetchDrafts(question.id, { signal }),
    refetchInterval: (q) => (q.state.data?.active_job ? 2500 : false),
  });
  const selected = useQuery({
    queryKey: ['draft', versionId],
    queryFn: ({ signal }) => fetchDraft(versionId, { signal }),
    enabled: Boolean(versionId),
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['drafts', question.id] });
    queryClient.invalidateQueries({ queryKey: ['question', question.id] });
  };
  const generate = useMutation({
    mutationFn: () => generateDraft(question.id),
    onSuccess: () => {
      toast.show('Drafting started. This can take a minute.', 'info');
      refresh();
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  const move = useMutation({
    mutationFn: (to) => transitionQuestion(question.id, to),
    onSuccess: (data) => {
      toast.show(`Question moved to ${data.question.status.replace('_', ' ')}.`);
      refresh();
    },
    onError: (err) => toast.show(err.message, 'error'),
  });

  const job = drafts.data?.active_job;
  const draft = versionId ? selected.data?.draft : drafts.data?.latest;
  const canDraft = isAssignee && ['assigned', 'drafting', 'in_review'].includes(question.status);
  const canEdit = isAssignee && ['drafting', 'in_review', 'approved'].includes(question.status);

  return (
    <Card aria-label="Answer">
      <CardHeader
        title="Answer"
        icon={Sparkles}
        description="Every claim cites an exact quote. Code checks quotes and numbers; gpt-oss-20b checks support."
        actions={
          drafts.data?.drafts?.length > 1 && (
            <select
              value={versionId}
              onChange={(e) => setVersionId(e.target.value)}
              aria-label="Version"
              className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
            >
              <option value="">Latest (v{drafts.data.drafts[0].version})</option>
              {drafts.data.drafts.slice(1).map((d) => (
                <option key={d.id} value={d.id}>
                  v{d.version} · {d.source} · {formatUtc(d.created_at)}
                </option>
              ))}
            </select>
          )
        }
      />
      <AnimatePresence>
        {job && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="mx-5 mt-4 flex items-center gap-2 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-800"
            role="status"
          >
            <span className="h-2 w-2 animate-pulse-soft rounded-full bg-brand-500" />
            {STAGES[job.progress?.stage] ?? 'Working'}
            {job.status === 'waiting_for_quota' &&
              job.resume_at &&
              ` until ${formatUtc(job.resume_at)}`}
          </motion.div>
        )}
      </AnimatePresence>
      {editing ? (
        <Editor draft={draft} questionId={question.id} onDone={() => setEditing(false)} />
      ) : drafts.isPending ? (
        <LoadingState label="Loading drafts…" rows={2} />
      ) : !draft ? (
        <div className="p-5">
          <EmptyState
            kind="questions"
            title="No draft yet"
            message={
              isAssignee
                ? 'Generate a first draft from the evidence.'
                : 'The assigned expert generates and edits drafts.'
            }
            action={
              canDraft && (
                <Button
                  icon={Sparkles}
                  onClick={() => generate.mutate()}
                  loading={generate.isPending}
                >
                  Generate draft
                </Button>
              )
            }
          />
        </div>
      ) : (
        <div className="space-y-4 p-5">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <Badge tone={draft.answer_status === 'answered' ? 'blue' : 'amber'}>
              {draft.answer_status === 'answered' ? 'Answered' : 'Insufficient evidence'}
            </Badge>
            <span>
              v{draft.version} · {draft.source === 'llm' ? draft.model : draft.created_by} ·{' '}
              {formatUtc(draft.created_at)}
            </span>
            <span className="font-mono" title={draft.content_hash}>
              #{draft.content_hash?.slice(0, 10)}
            </span>
          </div>
          {draft.answer_status === 'insufficient_evidence' && (
            <div className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900 ring-1 ring-amber-200">
              <p className="font-semibold">The dossier does not answer this question.</p>
              <ul className="mt-1 list-disc pl-5">
                {draft.missing_information.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            </div>
          )}
          <ol className="space-y-3">
            {draft.claims.map((claim, i) => (
              <Claim
                key={claim.id}
                claim={claim}
                index={i}
                onOpen={(c) =>
                  onOpenSource({
                    documentId: c.document_id,
                    page: c.page,
                    chunkId: c.chunk_id,
                    quote: c.quote,
                  })
                }
              />
            ))}
          </ol>
          {draft.answer_status === 'answered' && draft.missing_information.length > 0 && (
            <p className="text-xs text-slate-500">
              Not covered: {draft.missing_information.join('; ')}
            </p>
          )}
          <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-4">
            {canEdit && !versionId && (
              <Button variant="secondary" icon={PenLine} onClick={() => setEditing(true)}>
                Edit
              </Button>
            )}
            {canDraft && (
              <Button
                variant="secondary"
                icon={FilePlus2}
                onClick={() => generate.mutate()}
                loading={generate.isPending}
                disabled={Boolean(job)}
              >
                New draft
              </Button>
            )}
            {isAssignee && question.status === 'drafting' && (
              <Button icon={Send} onClick={() => move.mutate('in_review')} loading={move.isPending}>
                Ready for review
              </Button>
            )}
            {isAssignee && question.status === 'in_review' && (
              <Button
                icon={Send}
                onClick={() => move.mutate('pending_approval')}
                loading={move.isPending}
              >
                Submit for approval
              </Button>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
