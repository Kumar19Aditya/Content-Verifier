/** `permission` hides an item from roles that cannot use it (the server enforces it too). */
export const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', end: true },
  { to: '/letters', label: 'Letters' },
  { to: '/questions', label: 'Questions' },
  { to: '/documents', label: 'Documents' },
  { to: '/audit', label: 'Audit log', permission: 'audit.read' },
  { to: '/status', label: 'System status' },
];

export const ROLE_LABELS = {
  coordinator: 'Coordinator',
  expert: 'Expert',
  approver: 'Approver',
  admin: 'Admin',
};
