import { useState } from 'react';
import { motion } from 'motion/react';
import { Table2 } from 'lucide-react';

/**
 * Horizontal bar chart for one series (no legend needed). Bars grow from the baseline,
 * carry a direct value label, show a tooltip on hover/focus, and can switch to a table.
 * Color: series slot 1 of the reference palette; text stays in text inks.
 */
export function BarChart({ title, data, unit = '', valueLabel = 'Count', formatValue = (v) => v }) {
  const [table, setTable] = useState(false);
  const [hover, setHover] = useState(null);
  const max = Math.max(...data.map((d) => d.value ?? 0), 1);
  return (
    <figure className="m-0">
      <div className="mb-3 flex items-center justify-between">
        <figcaption className="text-sm font-semibold text-slate-800">{title}</figcaption>
        <button
          type="button"
          onClick={() => setTable((t) => !t)}
          aria-pressed={table}
          className="flex items-center gap-1 rounded-md px-2 py-1 text-xs text-slate-500 hover:bg-slate-100"
        >
          <Table2 className="h-3.5 w-3.5" aria-hidden="true" />
          {table ? 'Show chart' : 'Show table'}
        </button>
      </div>
      {table ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500">
              <th className="py-1 font-medium">Category</th>
              <th className="py-1 text-right font-medium">{valueLabel}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.map((d) => (
              <tr key={d.label}>
                <td className="py-1.5 text-slate-700">{d.label}</td>
                <td className="py-1.5 text-right tabular-nums text-slate-900">
                  {d.value === null ? '—' : `${formatValue(d.value)}${unit}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <ul className="space-y-2" role="list" aria-label={title}>
          {data.map((d, i) => {
            const pct = d.value ? (d.value / max) * 100 : 0;
            return (
              <li
                key={d.label}
                className="relative grid grid-cols-[8.5rem_1fr] items-center gap-3"
                onMouseEnter={() => setHover(d.label)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(d.label)}
                onBlur={() => setHover(null)}
                tabIndex={0}
                aria-label={`${d.label}: ${d.value === null ? 'no data' : `${formatValue(d.value)}${unit}`}`}
              >
                <span className="truncate text-xs text-slate-600">{d.label}</span>
                <div className="flex h-6 items-center">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${pct}%` }}
                    transition={{ duration: 0.7, delay: i * 0.05, ease: [0.22, 1, 0.36, 1] }}
                    className="h-full rounded-r-[4px]"
                    style={{
                      background: 'var(--viz-series-1)',
                      opacity: hover && hover !== d.label ? 0.45 : 1,
                      minWidth: d.value ? 4 : 0,
                    }}
                  />
                  <span className="ml-2 text-xs tabular-nums text-slate-700">
                    {d.value === null ? '—' : `${formatValue(d.value)}${unit}`}
                  </span>
                </div>
                {hover === d.label && d.detail && (
                  <motion.div
                    role="tooltip"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="pointer-events-none absolute -top-9 left-36 z-10 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs whitespace-nowrap text-white shadow-lg"
                  >
                    {d.detail}
                  </motion.div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </figure>
  );
}
