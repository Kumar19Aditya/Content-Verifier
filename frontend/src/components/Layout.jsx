import { useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigation } from 'react-router';
import { AnimatePresence, LayoutGroup, motion } from 'motion/react';
import { FlaskConical, LogOut, PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import { LogoMark } from '../assets/illustrations.jsx';
import { hasPermission, useLogout, useMe } from '../lib/auth.js';
import { NAV_ITEMS, ROLE_LABELS } from '../lib/nav.js';
import { UsageMeter } from './UsageMeter.jsx';

function initials(name = '') {
  return name
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();
}

function SideNav({ items, collapsed }) {
  return (
    <nav aria-label="Main" className="flex-1 space-y-1 px-3 py-4">
      <LayoutGroup id="sidenav">
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              title={collapsed ? item.label : undefined}
              className={({ isActive }) =>
                [
                  'relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors',
                  isActive ? 'text-white' : 'text-slate-400 hover:bg-white/5 hover:text-slate-100',
                ].join(' ')
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <motion.span
                      layoutId="nav-active"
                      className="absolute inset-0 rounded-xl bg-gradient-to-r from-brand-600/90 to-brand-500/60 shadow-lg shadow-brand-900/40"
                      transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                    />
                  )}
                  <Icon className="relative h-[18px] w-[18px] shrink-0" aria-hidden="true" />
                  <span className={`relative ${collapsed ? 'sr-only' : ''}`}>{item.label}</span>
                </>
              )}
            </NavLink>
          );
        })}
      </LayoutGroup>
    </nav>
  );
}

function UserMenu({ user, collapsed }) {
  const logout = useLogout();
  return (
    <div className="border-t border-white/10 p-3">
      <div
        className={`flex items-center gap-3 rounded-xl p-2 ${collapsed ? 'justify-center' : ''}`}
      >
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand-400 to-teal-400 text-sm font-bold text-ink">
          {initials(user.name)}
        </span>
        <div className={`min-w-0 flex-1 ${collapsed ? 'sr-only' : ''}`}>
          <p className="truncate text-sm font-medium text-white">{user.name}</p>
          <p className="truncate text-xs text-slate-400">{user.email}</p>
          <p className="mt-1 inline-block rounded-md bg-white/10 px-1.5 py-0.5 text-[11px] font-semibold text-teal-200">
            {ROLE_LABELS[user.role] ?? user.role}
          </p>
        </div>
      </div>
      <button
        type="button"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
        className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-300 transition hover:bg-white/10 hover:text-white disabled:opacity-50"
      >
        <LogOut className="h-4 w-4" aria-hidden="true" />
        <span className={collapsed ? 'sr-only' : ''}>
          {logout.isPending ? 'Signing out…' : 'Sign out'}
        </span>
      </button>
    </div>
  );
}

export function Layout() {
  const navigation = useNavigation();
  const location = useLocation();
  const { data: user } = useMe();
  const [collapsed, setCollapsed] = useState(false);
  const items = NAV_ITEMS.filter(
    (item) => !item.permission || hasPermission(user, item.permission),
  );
  const section = location.pathname.split('/')[1] || 'dashboard';

  return (
    <div className="flex min-h-screen bg-slate-50">
      <motion.aside
        animate={{ width: collapsed ? 76 : 256 }}
        transition={{ type: 'spring', stiffness: 300, damping: 32 }}
        className="sticky top-0 flex h-screen shrink-0 flex-col overflow-hidden bg-gradient-to-b from-ink via-[#0f1a3a] to-brand-950 text-white"
      >
        <div className="flex items-center gap-3 px-5 pt-5 pb-3">
          <LogoMark className="h-9 w-9 shrink-0" />
          <div className={collapsed ? 'sr-only' : ''}>
            <p className="text-sm font-semibold leading-tight">HA Question Copilot</p>
            <p className="text-xs text-slate-400">Drafts for people to review</p>
          </div>
        </div>
        <SideNav items={items} collapsed={collapsed} />
        <button
          type="button"
          onClick={() => setCollapsed((c) => !c)}
          className="mx-3 mb-2 flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-slate-400 hover:bg-white/5 hover:text-white"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
          )}
          {!collapsed && 'Collapse'}
        </button>
        {user && <UserMenu user={user} collapsed={collapsed} />}
      </motion.aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-4 border-b border-slate-200/70 bg-white/80 px-6 py-3 backdrop-blur-md">
          <div className="flex items-center gap-2 text-xs text-amber-900">
            <FlaskConical className="h-4 w-4 text-amber-500" aria-hidden="true" />
            <span>
              Use only public or synthetic documents. Text is sent to the Groq API. The app never
              sends anything to a regulator.
            </span>
          </div>
          <UsageMeter />
        </header>
        <div
          className={`h-0.5 bg-gradient-to-r from-brand-500 via-teal-400 to-brand-500 transition-opacity ${
            navigation.state === 'loading' ? 'animate-pulse-soft opacity-100' : 'opacity-0'
          }`}
          aria-hidden="true"
        />
        <main className="flex-1 px-6 py-6 lg:px-8" aria-busy={navigation.state === 'loading'}>
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={section}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              className="mx-auto max-w-7xl"
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
    </div>
  );
}
