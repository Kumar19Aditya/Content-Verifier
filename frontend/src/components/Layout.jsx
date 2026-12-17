import { NavLink, Outlet, useNavigation } from 'react-router';
import { NAV_ITEMS } from '../lib/nav.js';

function navClass({ isActive }) {
  return [
    'block rounded-md px-3 py-2 text-sm font-medium',
    isActive ? 'bg-blue-50 text-blue-800' : 'text-slate-700 hover:bg-slate-100',
  ].join(' ');
}

export function Layout() {
  const navigation = useNavigation();
  return (
    <div className="flex min-h-screen">
      <aside className="w-60 shrink-0 border-r border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-4 py-4">
          <p className="text-sm font-semibold text-slate-900">HA Question Copilot</p>
          <p className="text-xs text-slate-500">Drafts for people to review</p>
        </div>
        <nav aria-label="Main" className="space-y-1 p-3">
          {NAV_ITEMS.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end} className={navClass}>
              {item.label}
            </NavLink>
          ))}
        </nav>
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
