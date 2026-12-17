import { motion } from 'motion/react';

export function ProgressBar({ value, total, tone = 'bg-brand-500', label = null }) {
  const pct = total ? Math.round((value / total) * 100) : 0;
  return (
    <div>
      {label && (
        <div className="mb-1 flex justify-between text-xs text-slate-500">
          <span>{label}</span>
          <span className="tabular-nums">
            {value}/{total}
          </span>
        </div>
      )}
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
        <motion.div
          className={`h-full rounded-full ${tone}`}
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.7, ease: 'easeOut' }}
        />
      </div>
    </div>
  );
}
