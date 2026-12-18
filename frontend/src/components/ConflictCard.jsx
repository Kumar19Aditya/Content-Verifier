import { useState } from 'react';
import { motion } from 'motion/react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowLeftRight, Scale } from 'lucide-react';
import { resolveConflict } from '../lib/api.js';
import { Badge } from './ui/Badge.jsx';
import { Button } from './ui/Button.jsx';
import { inputClass } from './ui/Field.jsx';
import { useToast } from './ui/toastContext.js';

const SEVERITY = { critical: 'red', major: 'amber', minor: 'slate' };
const METRICS = {
  orr: 'Objective response rate',
  median_pfs: 'Median PFS',
  pfs_hr: 'PFS hazard ratio',
  median_dor: 'Median duration of response',
  os_hr: 'OS hazard ratio',
  grade3_hepatotoxicity_rate: 'Grade 3+ hepatotoxicity',
  ild_rate: 'ILD rate',
  qtc_over_500_rate: 'QTcF > 500 ms',
  discontinuation_rate: 'Discontinuation due to AEs',
  fatal_ae_rate: 'Fatal adverse events',
  shelf_life: 'Shelf life',
  batch_size: 'Batch size',
  dose_regimen: 'Dose regimen',
  half_life: 'Half-life',
  impurity_a_limit: 'Impurity A limit',
};

function Statement({ s, side }) {
  return (
    <div className="flex-1 rounded-xl bg-slate-50 p-4">
      <p className="text-[11px] font-semibold tracking-wide text-slate-400 uppercase">
        {side} · {s.source_type}
      </p>
      <p className="mt-1 text-sm font-medium text-slate-800">{s.label}</p>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">{s.value}</p>
      <p className="mt-2 text-xs text-slate-600 italic">“{s.quote}”</p>
      <p className="mt-2 text-xs text-slate-500">
        Population: {s.population ?? '—'} · cutoff: {s.data_cutoff ?? '—'}
      </p>
    </div>
  );
}

export function ConflictCard({ conflict, canResolve, index = 0 }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [resolution, setResolution] = useState('corrected');
  const [reason, setReason] = useState('');
  const resolve = useMutation({
    mutationFn: () => resolveConflict(conflict.id, resolution, reason),
    onSuccess: () => {
      toast.show('Conflict resolved.');
      queryClient.invalidateQueries({ queryKey: ['conflicts'] });
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  return (
    <motion.li
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(index * 0.04, 0.3) }}
      className="card p-5"
      aria-label={`Conflict: ${METRICS[conflict.metric] ?? conflict.metric}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Scale className="h-4 w-4 text-slate-400" aria-hidden="true" />
        <h3 className="font-semibold text-slate-900">
          {METRICS[conflict.metric] ?? conflict.metric}
        </h3>
        <Badge tone={SEVERITY[conflict.severity]}>{conflict.severity}</Badge>
        <Badge tone={conflict.status === 'open' ? 'red' : 'green'} dot>
          {conflict.status}
        </Badge>
        <span className="text-xs text-slate-400">
          found by {conflict.detected_by === 'code' ? 'code comparison' : 'gpt-oss-120b'}
        </span>
      </div>
      <div className="mt-4 flex flex-col items-stretch gap-3 md:flex-row md:items-center">
        <Statement s={conflict.statement_a} side="A" />
        <ArrowLeftRight className="mx-auto h-5 w-5 shrink-0 text-slate-300" aria-hidden="true" />
        <Statement s={conflict.statement_b} side="B" />
      </div>
      <p className="mt-3 text-sm text-slate-600">{conflict.reason}</p>
      {conflict.status === 'resolved' ? (
        <p className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
          {conflict.resolution?.replace('_', ' ')} by {conflict.resolved_by}:{' '}
          {conflict.resolution_reason}
        </p>
      ) : (
        canResolve && (
          <form
            className="mt-4 flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              resolve.mutate();
            }}
          >
            <select
              value={resolution}
              onChange={(e) => setResolution(e.target.value)}
              aria-label="Resolution"
              className="rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm"
            >
              <option value="corrected">Corrected</option>
              <option value="accepted_difference">Accepted difference</option>
              <option value="not_a_conflict">Not a conflict</option>
            </select>
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Written reason (required)"
              aria-label="Reason"
              minLength={5}
              required
              className={`${inputClass} mt-0 flex-1`}
            />
            <Button type="submit" loading={resolve.isPending}>
              Resolve
            </Button>
          </form>
        )
      )}
    </motion.li>
  );
}
