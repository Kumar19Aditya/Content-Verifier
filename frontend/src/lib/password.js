export const MIN_LENGTH = 12;

/** 0-4: length first (the server requires 12+), then variety. */
export function passwordScore(pw) {
  if (pw.length < MIN_LENGTH) return pw.length ? 1 : 0;
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((r) => r.test(pw)).length;
  return Math.min(4, 2 + (pw.length >= 16 ? 1 : 0) + (kinds >= 3 ? 1 : 0));
}

export const LEVELS = [
  { label: 'Enter a password', color: 'bg-slate-200' },
  { label: `Too short — at least ${MIN_LENGTH} characters`, color: 'bg-red-500' },
  { label: 'Acceptable', color: 'bg-amber-500' },
  { label: 'Good', color: 'bg-emerald-500' },
  { label: 'Strong', color: 'bg-emerald-600' },
];
