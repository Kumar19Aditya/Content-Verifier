export const inputClass =
  'mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm transition focus:border-brand-500 focus:ring-4 focus:ring-brand-100 focus:outline-none';

export function Field({ label, hint = null, children, className = '' }) {
  return (
    <label className={`block text-sm font-medium text-slate-700 ${className}`}>
      {label}
      {hint && <span className="ml-1 font-normal text-slate-400">{hint}</span>}
      {children}
    </label>
  );
}
