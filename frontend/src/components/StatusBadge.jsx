const STYLES = {
  queued: 'bg-slate-100 text-slate-700',
  processing: 'bg-blue-100 text-blue-800',
  ready: 'bg-green-100 text-green-800',
  failed: 'bg-red-100 text-red-800',
};

const STAGES = {
  queued: 'Waiting for the worker',
  extracting: 'Extracting text',
  chunking: 'Splitting into passages',
  indexing: 'Indexing',
  finalizing: 'Finishing',
  retry_scheduled: 'Retrying soon',
  requeued_on_shutdown: 'Waiting for the worker',
};

export function StatusBadge({ status }) {
  return (
    <span
      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${STYLES[status] ?? STYLES.queued}`}
    >
      {status}
    </span>
  );
}

/** Live progress of a queued or running processing job. */
export function JobProgress({ job }) {
  if (!job || !['queued', 'running'].includes(job.status)) return null;
  const { stage, done, total } = job.progress ?? {};
  const pct = total ? Math.round((done / total) * 100) : null;
  return (
    <div className="mt-1 w-40" aria-label="Processing progress">
      <p className="text-xs text-slate-600">
        {STAGES[stage] ?? stage}
        {pct !== null && ` · ${done}/${total}`}
        {job.attempts > 1 && ` · attempt ${job.attempts}`}
      </p>
      {pct !== null && (
        <div className="mt-1 h-1.5 rounded bg-slate-200">
          <div className="h-1.5 rounded bg-blue-600" style={{ width: `${pct}%` }} />
        </div>
      )}
    </div>
  );
}
