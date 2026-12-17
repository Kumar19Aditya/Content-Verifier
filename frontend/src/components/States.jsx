import { motion } from 'motion/react';
import { RefreshCw } from 'lucide-react';
import { EmptyIllustration, ErrorIllustration } from '../assets/illustrations.jsx';
import { SkeletonRows } from './ui/Skeleton.jsx';
import { Button } from './ui/Button.jsx';

export function LoadingState({ label = 'Loading…', rows = 4 }) {
  return (
    <div role="status" aria-live="polite" className="card overflow-hidden">
      <p className="sr-only">{label}</p>
      <div className="flex items-center gap-2 border-b border-slate-100 px-5 py-3 text-sm text-slate-500">
        <span className="h-2 w-2 animate-pulse-soft rounded-full bg-brand-500" aria-hidden="true" />
        <span aria-hidden="true">{label}</span>
      </div>
      <SkeletonRows rows={rows} />
    </div>
  );
}

export function EmptyState({ title, message, action = null, kind = 'documents' }) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.35 }}
      className="card flex flex-col items-center px-6 py-12 text-center"
    >
      <EmptyIllustration kind={kind} />
      <h2 className="mt-4 text-base font-semibold text-slate-900">{title}</h2>
      {message && <p className="mt-1.5 max-w-md text-sm text-slate-500">{message}</p>}
      {action && <div className="mt-5">{action}</div>}
    </motion.div>
  );
}

export function ErrorState({ title = 'Something went wrong', error, onRetry = null }) {
  const message = error?.message ?? String(error ?? 'Unknown error');
  const requestId = error?.requestId;
  return (
    <motion.div
      role="alert"
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="card flex flex-col items-center border-red-100 px-6 py-10 text-center"
    >
      <ErrorIllustration />
      <h2 className="mt-3 font-semibold text-red-800">{title}</h2>
      <p className="mt-1 max-w-md text-sm text-red-700">{message}</p>
      {requestId && <p className="mt-1 font-mono text-xs text-red-500">Request ID: {requestId}</p>}
      {onRetry && (
        <Button variant="danger" size="sm" icon={RefreshCw} onClick={onRetry} className="mt-4">
          Try again
        </Button>
      )}
    </motion.div>
  );
}
