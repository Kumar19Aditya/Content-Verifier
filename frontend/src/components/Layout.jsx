import { NavLink, Outlet, useNavigation } from 'react-router';
import { hasPermission, useLogout, useMe } from '../lib/auth.js';
import { NAV_ITEMS, ROLE_LABELS } from '../lib/nav.js';

function navClass({ isActive }) {
  return [
    'block rounded-md px-3 py-2 text-sm font-medium',
    isActive ? 'bg-blue-50 text-blue-800' : 'text-slate-700 hover:bg-slate-100',
  ].join(' ');
}

function UserMenu({ user }) {
  const logout = useLogout();
  return (
    <div className="border-t border-slate-200 p-4">
      <p className="truncate text-sm font-medium text-slate-900">{user.name}</p>
      <p className="truncate text-xs text-slate-500">{user.email}</p>
      <p className="mt-1 inline-block rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
        {ROLE_LABELS[user.role] ?? user.role}
      </p>
      <button
        type="button"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
        className="mt-3 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
      >
        {logout.isPending ? 'Signing out…' : 'Sign out'}
      </button>
    </div>
  );
}

export function Layout() {
  const navigation = useNavigation();
  const { data: user } = useMe();
  const items = NAV_ITEMS.filter(
    (item) => !item.permission || hasPermission(user, item.permission),
  );
  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-4 py-4">
          <p className="text-sm font-semibold text-slate-900">HA Question Copilot</p>
          <p className="text-xs text-slate-500">Drafts for people to review</p>
        </div>
        <nav aria-label="Main" className="flex-1 space-y-1 p-3">
          {items.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end} className={navClass}>
              {item.label}
            </NavLink>
          ))}
        </nav>
        {user && <UserMenu user={user} />}
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="border-b border-amber-200 bg-amber-50 px-6 py-2 text-xs text-amber-900">
          Use only public or synthetic documents. Text is sent to the Groq API. The app never sends
          anything to a regulator.
        </div>
        <main className="flex-1 p-6" aria-busy={navigation.state === 'loading'}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
