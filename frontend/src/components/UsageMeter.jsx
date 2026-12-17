import { useQuery } from '@tanstack/react-query';
import { Cpu } from 'lucide-react';
import { fetchLlmUsage } from '../lib/api.js';
import { shortModel } from '../lib/format.js';

function tone(fraction) {
  if (fraction > 0.5) return 'bg-emerald-500';
  if (fraction > 0.2) return 'bg-amber-500';
  return 'bg-red-500';
}

/** Compact top-bar meter: requests left today per model. */
export function UsageMeter() {
  const usage = useQuery({
    queryKey: ['llmUsage'],
    queryFn: ({ signal }) => fetchLlmUsage({ signal }),
    refetchInterval: 30_000,
  });
  if (!usage.data) return null;
  return (
    <div
      className="hidden items-center gap-3 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs md:flex"
      aria-label="Groq quota left today"
    >
      <Cpu className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
      {usage.data.models.map((m) => {
        const left = m.today.requests_left / m.limits.requests_per_day;
        return (
          <span key={m.model} className="flex items-center gap-1.5" title={`${m.model}`}>
            <span className="font-medium text-slate-600">{shortModel(m.model)}</span>
            <span className="h-1.5 w-10 overflow-hidden rounded-full bg-slate-100">
              <span
                className={`block h-full rounded-full transition-all duration-700 ${m.blocked_until ? 'bg-red-500' : tone(left)}`}
                style={{ width: `${Math.max(left * 100, 3)}%` }}
              />
            </span>
            <span className="tabular-nums text-slate-500">{m.today.requests_left}</span>
          </span>
        );
      })}
    </div>
  );
}
