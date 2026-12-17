/** Whole days from today (local) until an ISO date (YYYY-MM-DD); negative if past. */
export function daysUntil(isoDate, today = new Date()) {
  if (!isoDate) return null;
  const [y, m, d] = isoDate.split('-').map(Number);
  const target = Date.UTC(y, m - 1, d);
  const now = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((target - now) / 86_400_000);
}

export function deadlineTone(days) {
  if (days === null) return 'slate';
  if (days < 0) return 'red';
  if (days <= 7) return 'amber';
  return 'green';
}

export function deadlineLabel(days) {
  if (days === null) return 'No deadline';
  if (days < 0) return `${-days} day${days === -1 ? '' : 's'} overdue`;
  if (days === 0) return 'Due today';
  return `${days} day${days === 1 ? '' : 's'} left`;
}
