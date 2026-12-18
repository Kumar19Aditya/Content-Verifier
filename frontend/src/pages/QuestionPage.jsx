import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { motion } from 'motion/react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, BookOpen, History, TriangleAlert } from 'lucide-react';
import { fetchConflicts, fetchEvidence, fetchQuestion } from '../lib/api.js';
import { STATUS_LABELS, STATUS_TONES, TOPIC_LABELS, TOPIC_TONES } from '../lib/labels.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { SourceDrawer } from '../components/SourceDrawer.jsx';
import { DraftPanel } from '../components/DraftPanel.jsx';
import { ReviewPanel } from '../components/ReviewPanel.jsx';
import { ConflictCard } from '../components/ConflictCard.jsx';
import { hasPermission } from '../lib/auth.js';
import { useMe } from '../lib/auth.js';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';

export function QuestionPage() {
  const { id } = useParams();
  const [source, setSource] = useState(null);
  const { data: user } = useMe();
  const question = useQuery({
    queryKey: ['question', id],
    queryFn: ({ signal }) => fetchQuestion(id, { signal }),
  });
  const conflicts = useQuery({
    queryKey: ['conflicts', 'question', id],
    queryFn: ({ signal }) => fetchConflicts({ questionId: id, signal }),
  });
  const evidence = useQuery({
    queryKey: ['evidence', id],
    queryFn: ({ signal }) => fetchEvidence(id, { signal }),
  });

  if (question.isPending) return <LoadingState label="Loading question…" />;
  if (question.isError)
    return <ErrorState error={question.error} onRetry={() => question.refetch()} />;
  const q = question.data.question;

  return (
    <>
      <Link
        to={`/letters/${q.letter_id}`}
        className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-brand-700"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Letter
      </Link>
      <PageHeader eyebrow={`${q.regulator} · question ${q.number}`} title={q.text} />
      <div className="mb-5 flex flex-wrap gap-2">
        <Badge tone={TOPIC_TONES[q.topic] ?? 'slate'}>{TOPIC_LABELS[q.topic] ?? q.topic}</Badge>
        <Badge tone={STATUS_TONES[q.status]}>{STATUS_LABELS[q.status] ?? q.status}</Badge>
        {q.assignee_name && <Badge tone="blue">{q.assignee_name}</Badge>}
      </div>
      {conflicts.data?.conflicts?.length > 0 && (
        <section aria-label="Contradictions for this question" className="mb-5">
          <h2 className="mb-3 font-semibold text-slate-900">Contradictions</h2>
          <ul className="space-y-3">
            {conflicts.data.conflicts.map((c) => (
              <ConflictCard
                key={c.id}
                conflict={c}
                canResolve={hasPermission(user, 'conflict.resolve')}
              />
            ))}
          </ul>
        </section>
      )}
      <div className="mb-5">
        <DraftPanel question={q} user={user} onOpenSource={setSource} />
      </div>
      <div className="mb-5">
        <ReviewPanel question={q} user={user} latestDraftId={q.latest_draft_id} />
      </div>
      {evidence.isPending ? (
        <LoadingState label="Searching the dossier…" />
      ) : evidence.isError ? (
        <ErrorState error={evidence.error} onRetry={() => evidence.refetch()} />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[3fr_2fr]">
          <Card aria-label="Evidence">
            <CardHeader
              title="Evidence"
              icon={BookOpen}
              description="Best passages from current document versions, reranked locally."
            />
            {evidence.data.weak && (
              <p className="mx-5 mt-4 flex items-center gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
                <TriangleAlert className="h-4 w-4" aria-hidden="true" /> Weak evidence: the dossier
                may not answer this question.
              </p>
            )}
            {evidence.data.passages.length === 0 ? (
              <div className="p-5">
                <EmptyState kind="search" title="No passages found" />
              </div>
            ) : (
              <ol className="space-y-3 p-5">
                {evidence.data.passages.map((p, i) => (
                  <motion.li
                    key={p.chunk_id}
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: i * 0.05 }}
                  >
                    <button
                      type="button"
                      onClick={() =>
                        setSource({
                          documentId: p.document_id,
                          page: p.page_start,
                          chunkId: p.chunk_id,
                        })
                      }
                      className="w-full rounded-xl border border-slate-200 bg-white p-4 text-left transition hover:border-brand-300 hover:shadow-md"
                    >
                      <p className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                        <span className="font-semibold text-slate-800">
                          #{i + 1} {p.title}
                        </span>
                        <span>v{p.version}</span>
                        <span>p. {p.page_start}</span>
                        {p.rerank_score !== null && (
                          <Badge tone="blue">score {p.rerank_score.toFixed(2)}</Badge>
                        )}
                      </p>
                      <p className="mt-2 line-clamp-4 text-sm text-slate-700">{p.text}</p>
                    </button>
                  </motion.li>
                ))}
              </ol>
            )}
          </Card>
          <Card aria-label="Similar past answers">
            <CardHeader title="Similar past answers" icon={History} />
            <ul className="space-y-3 p-5">
              {evidence.data.precedents.map((p) => (
                <li key={p.id} className="rounded-xl bg-slate-50 p-3 text-sm">
                  <p className="text-xs font-semibold text-slate-500">
                    {p.regulator} · {p.answered_on}
                  </p>
                  <p className="mt-1 font-medium text-slate-800">{p.question}</p>
                  <p className="mt-1 text-slate-600">{p.answer}</p>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
      <SourceDrawer source={source} onClose={() => setSource(null)} />
    </>
  );
}
