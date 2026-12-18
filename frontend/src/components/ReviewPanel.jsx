import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BadgeCheck, GitCompare, Lock, MessageSquare, ShieldAlert, Undo2 } from 'lucide-react';
import {
  addComment,
  approveQuestion,
  fetchApproval,
  fetchComments,
  fetchDiff,
  fetchDrafts,
  rejectQuestion,
} from '../lib/api.js';
import { hasPermission } from '../lib/auth.js';
import { formatUtc } from '../lib/format.js';
import { Button } from './ui/Button.jsx';
import { Card } from './ui/Card.jsx';
import { inputClass } from './ui/Field.jsx';
import { useToast } from './ui/toastContext.js';

function SignDialog({ question, draftId, meanings, onClose }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [password, setPassword] = useState('');
  const [meaning, setMeaning] = useState('approval');
  const sign = useMutation({
    mutationFn: () => approveQuestion(question.id, draftId, password, meaning),
    onSuccess: () => {
      toast.show('Answer approved and signed.', 'success', 'Signed');
      queryClient.invalidateQueries();
      onClose();
    },
  });
  return (
    <motion.div
      className="fixed inset-0 z-50 grid place-items-center bg-slate-900/40 p-4 backdrop-blur-sm"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
    >
      <motion.form
        role="dialog"
        aria-modal="true"
        aria-label="Sign approval"
        initial={{ scale: 0.95, y: 12 }}
        animate={{ scale: 1, y: 0 }}
        exit={{ scale: 0.95, opacity: 0 }}
        onSubmit={(e) => {
          e.preventDefault();
          sign.mutate();
        }}
        className="card w-full max-w-md p-6"
      >
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-50 text-emerald-700">
            <Lock className="h-5 w-5" aria-hidden="true" />
          </span>
          <div>
            <h2 className="font-semibold">Electronic signature</h2>
            <p className="text-xs text-slate-500">
              Re-enter your password to sign this exact version.
            </p>
          </div>
        </div>
        <fieldset className="mt-5 space-y-2">
          <legend className="text-sm font-medium text-slate-700">Meaning of this signature</legend>
          {Object.entries(meanings).map(([key, text]) => (
            <label key={key} className="flex items-start gap-2 text-sm text-slate-700">
              <input
                type="radio"
                name="meaning"
                value={key}
                checked={meaning === key}
                onChange={() => setMeaning(key)}
                className="mt-1"
              />
              {text}
            </label>
          ))}
        </fieldset>
        <label className="mt-4 block text-sm font-medium text-slate-700">
          Password
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            className={inputClass}
          />
        </label>
        {sign.isError && (
          <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {sign.error.message}
          </p>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" icon={BadgeCheck} loading={sign.isPending}>
            Approve and sign
          </Button>
        </div>
      </motion.form>
    </motion.div>
  );
}

function Diff({ questionId }) {
  const drafts = useQuery({
    queryKey: ['drafts', questionId],
    queryFn: ({ signal }) => fetchDrafts(questionId, { signal }),
  });
  const list = drafts.data?.drafts ?? [];
  const [a, setA] = useState('');
  const [b, setB] = useState('');
  const from = a || list[1]?.id;
  const to = b || list[0]?.id;
  const diff = useQuery({
    queryKey: ['diff', from, to],
    queryFn: ({ signal }) => fetchDiff(from, to, { signal }),
    enabled: Boolean(from && to && from !== to),
  });
  if (list.length < 2) return <p className="text-sm text-slate-500">Only one version so far.</p>;
  const select = (value, set, label) => (
    <select
      value={value}
      onChange={(e) => set(e.target.value)}
      aria-label={label}
      className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
    >
      {list.map((d) => (
        <option key={d.id} value={d.id}>
          v{d.version}
        </option>
      ))}
    </select>
  );
  return (
    <div>
      <div className="mb-3 flex items-center gap-2 text-sm">
        Compare {select(from, setA, 'From version')} with {select(to, setB, 'To version')}
      </div>
      <ul className="space-y-2 text-sm">
        {(diff.data?.changes ?? []).map((ch, i) => (
          <li
            key={i}
            className={`rounded-lg px-3 py-2 ${
              ch.op === 'added'
                ? 'bg-emerald-50 text-emerald-900'
                : ch.op === 'removed'
                  ? 'bg-red-50 text-red-900 line-through'
                  : ch.op === 'changed'
                    ? 'bg-amber-50'
                    : 'text-slate-500'
            }`}
          >
            {ch.op === 'changed'
              ? ch.words.map((w, k) => (
                  <span
                    key={k}
                    className={
                      w.startsWith('+ ')
                        ? 'bg-emerald-200/70'
                        : w.startsWith('- ')
                          ? 'bg-red-200/70 line-through'
                          : ''
                    }
                  >
                    {w.slice(2)}{' '}
                  </span>
                ))
              : ch.text}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ReviewPanel({ question, user, latestDraftId }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [signing, setSigning] = useState(false);
  const [reason, setReason] = useState('');
  const [text, setText] = useState('');
  const [tab, setTab] = useState('approval');
  const approval = useQuery({
    queryKey: ['approval', question.id, question.status, latestDraftId],
    queryFn: ({ signal }) => fetchApproval(question.id, { signal }),
  });
  const comments = useQuery({
    queryKey: ['comments', question.id],
    queryFn: ({ signal }) => fetchComments(question.id, { signal }),
  });
  const rejectM = useMutation({
    mutationFn: () => rejectQuestion(question.id, reason),
    onSuccess: () => {
      toast.show('Returned to the expert for review.');
      setReason('');
      queryClient.invalidateQueries();
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  const commentM = useMutation({
    mutationFn: () => addComment(question.id, text),
    onSuccess: () => {
      setText('');
      queryClient.invalidateQueries({ queryKey: ['comments', question.id] });
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  const isApprover = hasPermission(user, 'draft.approve');
  const blockers = approval.data?.blockers ?? [];
  const tabs = [
    ['approval', 'Approval', ShieldAlert],
    ['comments', `Comments (${comments.data?.comments?.length ?? 0})`, MessageSquare],
    ['versions', 'Compare versions', GitCompare],
  ];
  return (
    <Card aria-label="Review">
      <div className="flex gap-1 border-b border-slate-100 px-3 pt-3">
        {tabs.map(([key, label, Icon]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            aria-pressed={tab === key}
            className={`relative flex items-center gap-1.5 rounded-t-lg px-3 py-2 text-sm font-medium ${
              tab === key ? 'text-brand-700' : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
            {label}
            {tab === key && (
              <motion.span
                layoutId="review-tab"
                className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-brand-600"
              />
            )}
          </button>
        ))}
      </div>
      <div className="p-5">
        {tab === 'approval' && (
          <div className="space-y-4">
            {(approval.data?.signatures ?? []).map((s) => (
              <div
                key={s.signature_hash}
                className="flex items-start gap-3 rounded-xl bg-emerald-50 p-4 text-sm text-emerald-900 ring-1 ring-emerald-200"
              >
                <BadgeCheck className="h-5 w-5 shrink-0" aria-hidden="true" />
                <div>
                  <p className="font-semibold">
                    Signed by {s.signer_name} · version {s.draft_version}
                  </p>
                  <p>{s.meaning_text}</p>
                  <p className="mt-1 font-mono text-[11px] break-all opacity-80">
                    {formatUtc(s.signed_at)} · SHA-256 {s.content_hash}
                  </p>
                </div>
              </div>
            ))}
            {question.status === 'pending_approval' && isApprover && (
              <>
                {blockers.length > 0 ? (
                  <ul className="space-y-1 rounded-xl bg-amber-50 p-4 text-sm text-amber-900 ring-1 ring-amber-200">
                    {blockers.map((b) => (
                      <li key={b}>• {b}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-emerald-700">All approval checks pass.</p>
                )}
                <div className="flex flex-wrap items-end gap-2">
                  <Button
                    icon={BadgeCheck}
                    disabled={blockers.length > 0}
                    onClick={() => setSigning(true)}
                  >
                    Approve and sign
                  </Button>
                  <form
                    className="flex flex-1 items-end gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      rejectM.mutate();
                    }}
                  >
                    <input
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder="Reason for rejection"
                      aria-label="Reason for rejection"
                      minLength={5}
                      required
                      className={`${inputClass} mt-0 flex-1`}
                    />
                    <Button type="submit" variant="danger" icon={Undo2} loading={rejectM.isPending}>
                      Reject
                    </Button>
                  </form>
                </div>
              </>
            )}
            {question.status !== 'pending_approval' && !approval.data?.signatures?.length && (
              <p className="text-sm text-slate-500">
                Approval opens when the expert submits the answer.
              </p>
            )}
          </div>
        )}
        {tab === 'comments' && (
          <div>
            <ul className="space-y-3">
              {(comments.data?.comments ?? []).map((c) => (
                <li key={c.id} className="rounded-xl bg-slate-50 p-3 text-sm">
                  <p className="text-xs text-slate-500">
                    {c.author_email} · {c.author_role} · {formatUtc(c.created_at)}
                  </p>
                  <p className="mt-1 text-slate-800">{c.text}</p>
                </li>
              ))}
            </ul>
            {hasPermission(user, 'comment.create') && (
              <form
                className="mt-3 flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  commentM.mutate();
                }}
              >
                <input
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder="Add a comment"
                  aria-label="Comment"
                  required
                  className={`${inputClass} mt-0 flex-1`}
                />
                <Button type="submit" loading={commentM.isPending}>
                  Post
                </Button>
              </form>
            )}
          </div>
        )}
        {tab === 'versions' && <Diff questionId={question.id} />}
      </div>
      <AnimatePresence>
        {signing && (
          <SignDialog
            question={question}
            draftId={latestDraftId}
            meanings={approval.data?.meanings ?? {}}
            onClose={() => setSigning(false)}
          />
        )}
      </AnimatePresence>
    </Card>
  );
}
