import { useState } from 'react';
import { motion } from 'motion/react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Radar } from 'lucide-react';
import { fetchConflicts, scanConflicts } from '../lib/api.js';
import { hasPermission, useMe } from '../lib/auth.js';
import { useProducts } from '../lib/products.js';
import { ConflictCard } from '../components/ConflictCard.jsx';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { Button } from '../components/ui/Button.jsx';
import { useToast } from '../components/ui/toastContext.js';

export function ConflictsPage() {
  const { data: user } = useMe();
  const toast = useToast();
  const queryClient = useQueryClient();
  const products = useProducts();
  const productId = products.data?.products?.[0]?.id ?? '';
  const [status, setStatus] = useState('open');
  const conflicts = useQuery({
    queryKey: ['conflicts', status, productId],
    queryFn: ({ signal }) => fetchConflicts({ status, productId, signal }),
    enabled: Boolean(productId),
  });
  const scan = useMutation({
    mutationFn: () => scanConflicts(productId),
    onSuccess: () => {
      toast.show('Scanning past answers and the dossier for contradictions.', 'info');
      setTimeout(() => queryClient.invalidateQueries({ queryKey: ['conflicts'] }), 5000);
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
  const list = conflicts.data?.conflicts ?? [];
  return (
    <>
      <PageHeader
        eyebrow="Consistency"
        title="Contradictions"
        description="Statements that disagree across dossier documents, past answers to regulators, and drafts. Serious ones block approval until resolved."
        actions={
          hasPermission(user, 'product.manage') && (
            <Button icon={Radar} onClick={() => scan.mutate()} loading={scan.isPending}>
              Scan for contradictions
            </Button>
          )
        }
      />
      <div className="mb-5 flex gap-2">
        {['open', 'resolved', ''].map((value) => (
          <button
            key={value || 'all'}
            type="button"
            aria-pressed={status === value}
            onClick={() => setStatus(value)}
            className={`relative rounded-full px-3 py-1.5 text-sm font-medium ${
              status === value ? 'text-white' : 'text-slate-600 hover:bg-white'
            }`}
          >
            {status === value && (
              <motion.span
                layoutId="conflict-filter"
                className="absolute inset-0 rounded-full bg-slate-900"
              />
            )}
            <span className="relative">
              {value ? value[0].toUpperCase() + value.slice(1) : 'All'}
            </span>
          </button>
        ))}
      </div>
      {conflicts.isPending ? (
        <LoadingState label="Loading contradictions…" />
      ) : conflicts.isError ? (
        <ErrorState error={conflicts.error} onRetry={() => conflicts.refetch()} />
      ) : list.length === 0 ? (
        <EmptyState
          kind="audit"
          title={status === 'open' ? 'No open contradictions' : 'Nothing here'}
          message="Run a scan after adding past answers or documents."
        />
      ) : (
        <ul className="space-y-4">
          {list.map((c, i) => (
            <ConflictCard
              key={c.id}
              conflict={c}
              index={i}
              canResolve={hasPermission(user, 'conflict.resolve')}
            />
          ))}
        </ul>
      )}
    </>
  );
}
