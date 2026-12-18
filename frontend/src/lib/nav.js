import {
  Activity,
  FileText,
  LayoutDashboard,
  Mail,
  MessagesSquare,
  Scale,
  ShieldCheck,
} from 'lucide-react';

/** `permission` hides an item from roles that cannot use it (the server enforces it too). */
export const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', end: true, icon: LayoutDashboard },
  { to: '/letters', label: 'Letters', icon: Mail },
  { to: '/questions', label: 'Questions', icon: MessagesSquare },
  { to: '/conflicts', label: 'Contradictions', icon: Scale },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/audit', label: 'Audit log', permission: 'audit.read', icon: ShieldCheck },
  { to: '/status', label: 'System status', icon: Activity },
];

export const ROLE_LABELS = {
  coordinator: 'Coordinator',
  expert: 'Expert',
  approver: 'Approver',
  admin: 'Admin',
};
