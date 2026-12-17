import { useState } from 'react';
import { Link } from 'react-router';
import { AnimatePresence, motion } from 'motion/react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarClock, ChevronRight, FileUp } from 'lucide-react';
import { fetchLetters, uploadLetter } from '../lib/api.js';
import { hasPermission, useMe } from '../lib/auth.js';
import { daysUntil, deadlineLabel, deadlineTone } from '../lib/dates.js';
import { LETTER_STATUS } from '../lib/labels.js';
import { useProducts } from '../lib/products.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { ProgressBar } from '../components/ProgressBar.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { JobProgress } from '../components/StatusBadge.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';
import { Field, inputClass } from '../components/ui/Field.jsx';
import { useToast } from '../components/ui/toastContext.js';

const REGULATORS = [
  ['FDA', 'US'],
  ['EMA', 'EU'],
  ['PMDA', 'JP'],
  ['Health Canada', 'CA'],
  ['MHRA', 'UK'],
  ['TGA', 'AU'],
  ['Swissmedic', 'CH'],
];
const ACTIVE = new Set(['queued', 'splitting']);

function UploadLetter({ productId }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [file, setFile] = useState(null);
  const [regulator, setRegulator] = useState('FDA');
  const [title, setTitle] = useState('');
  const [received, setReceived] = useState('');
  const [deadline, setDeadline] = useState('');
  const [inputKey, setInputKey] = useState(0);
  const country = REGULATORS.find(([r]) => r === regulator)?.[1] ?? '';
  const upload = useMutation({
    mutationFn: () =>
      uploadLetter({
        file,
        product_id: productId,
        regulator,
        country,
        title: title.trim(),
        received_date: received,
        deadline,
      }),
    onSuccess: (data) => {
      toast.show(`“${data.letter.title}” is queued for splitting.`, 'success', 'Letter uploaded');
      setFile(null);
      setTitle('');
      setInputKey((k) => k + 1);
      queryClient.invalidateQueries({ queryKey: ['letters'] });
    },
  });
  return (
    <Card aria-label="Upload a letter" className="mb-6">
      <CardHeader
        title="Upload a regulator letter"
        icon={FileUp}
        description="The worker splits it into questions with gpt-oss-20b and checks every question against the letter text."
      />
      <form
        className="grid gap-4 p-5 md:grid-cols-6"
        onSubmit={(e) => {
          e.preventDefault();
          if (file) upload.mutate();
        }}
      >
        <Field label="Letter (PDF or DOCX)" className="md:col-span-2">
          <input
            key={inputKey}
            type="file"
            accept=".pdf,.docx"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="mt-1.5 block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:font-medium file:text-brand-700"
          />
        </Field>
        <Field label="Regulator">
          <select
            value={regulator}
            onChange={(e) => setRegulator(e.target.value)}
            className={inputClass}
          >
            {REGULATORS.map(([r]) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </Field>
        <Field label="Title" hint="(optional)" className="md:col-span-3">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="From the file name"
            className={inputClass}
          />
        </Field>
        <Field label="Received">
          <input
            type="date"
            value={received}
            onChange={(e) => setReceived(e.target.value)}
            className={inputClass}
          />
        </Field>
        <Field label="Response due">
          <input
            type="date"
            value={deadline}
            onChange={(e) => setDeadline(e.target.value)}
            className={inputClass}
          />
        </Field>
        <div className="flex items-end md:col-span-4">
          <Button type="submit" icon={FileUp} disabled={!file} loading={upload.isPending}>
            {upload.isPending ? 'Uploading…' : 'Upload letter'}
          </Button>
          {upload.isError && (
            <p role="alert" className="ml-4 text-sm text-red-700">
              {upload.error.message}
            </p>
          )}
        </div>
      </form>
    </Card>
  );
}

function LetterCard({ letter, index }) {
  const status = LETTER_STATUS[letter.status] ?? LETTER_STATUS.queued;
  const days = daysUntil(letter.deadline);
  return (
    <motion.li
      layout
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(index * 0.04, 0.4), duration: 0.35 }}
    >
      <Link
        to={`/letters/${letter.id}`}
        className="card group flex h-full flex-col p-5 transition hover:-translate-y-0.5 hover:shadow-[var(--shadow-lift)]"
      >
        <div className="flex items-start justify-between gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-brand-50 to-teal-50 text-sm font-bold text-brand-700 ring-1 ring-brand-100">
            {letter.regulator.slice(0, 4)}
          </span>
          <Badge tone={status.tone} dot pulse={ACTIVE.has(letter.status)}>
            {status.label}
          </Badge>
        </div>
        <h3 className="mt-3 line-clamp-2 font-semibold text-slate-900 group-hover:text-brand-700">
          {letter.title}
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          {letter.regulator} · {letter.country}
          {letter.received_date && ` · received ${letter.received_date}`}
        </p>
        <JobProgress job={letter.job} />
        {letter.status === 'failed' && <p className="mt-2 text-xs text-red-700">{letter.error}</p>}
        <div className="mt-auto pt-4">
          <ProgressBar
            label={`${letter.progress?.total ?? letter.question_count ?? 0} questions`}
            value={letter.progress?.approved ?? 0}
            total={letter.progress?.total || 1}
            tone="bg-emerald-500"
          />
          <div className="mt-3 flex items-center justify-between text-xs">
            <Badge tone={deadlineTone(days)}>
              <CalendarClock className="h-3 w-3" aria-hidden="true" />
              {letter.deadline ? deadlineLabel(days) : 'No deadline'}
            </Badge>
            <ChevronRight className="h-4 w-4 text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-brand-500" />
          </div>
        </div>
      </Link>
    </motion.li>
  );
}

export function LettersPage() {
  const { data: user } = useMe();
  const products = useProducts();
  const productId = products.data?.products?.[0]?.id ?? '';
  const letters = useQuery({
    queryKey: ['letters', productId],
    queryFn: ({ signal }) => fetchLetters({ productId, signal }),
    enabled: Boolean(productId),
    refetchInterval: (q) =>
      q.state.data?.letters?.some((l) => ACTIVE.has(l.status)) ? 2500 : false,
  });
  const canUpload = hasPermission(user, 'letter.upload');

  if (products.isPending) return <LoadingState label="Loading…" />;
  if (products.isError)
    return <ErrorState error={products.error} onRetry={() => products.refetch()} />;
  if (!productId)
    return (
      <>
        <PageHeader title="Letters" />
        <EmptyState
          kind="letters"
          title="No products yet"
          message="Create a product on the Documents page first."
        />
      </>
    );

  const list = letters.data?.letters ?? [];
  return (
    <>
      <PageHeader
        eyebrow="Inbox"
        title="Letters"
        description="Letters from health authorities, split into questions you can review, assign and answer."
      />
      {canUpload && <UploadLetter productId={productId} />}
      {letters.isPending ? (
        <LoadingState label="Loading letters…" />
      ) : letters.isError ? (
        <ErrorState error={letters.error} onRetry={() => letters.refetch()} />
      ) : list.length === 0 ? (
        <EmptyState
          kind="letters"
          title="No letters yet"
          message="Uploaded regulator letters will appear here."
        />
      ) : (
        <ul className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          <AnimatePresence>
            {list.map((letter, i) => (
              <LetterCard key={letter.id} letter={letter} index={i} />
            ))}
          </AnimatePresence>
        </ul>
      )}
    </>
  );
}
