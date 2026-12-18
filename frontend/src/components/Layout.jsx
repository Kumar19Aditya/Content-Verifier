import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigation } from 'react-router';
import { AnimatePresence, LayoutGroup, motion } from 'motion/react';
import { FlaskConical, LogOut, Menu, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react';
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

function Brand({ collapsed = false }) {
  return (
    <div className="flex items-center gap-3">
      <LogoMark className="h-9 w-9 shrink-0" />
      <div className={collapsed ? 'sr-only' : ''}>
        <p className="text-sm leading-tight font-semibold">HA Question Copilot</p>
        <p className="text-xs text-slate-400">Drafts for people to review</p>
      </div>
    </div>
  );
}

function SideNav({ items, collapsed, id, onNavigate }) {
  return (
    <nav aria-label="Main" className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
      <LayoutGroup id={id}>
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              title={collapsed ? item.label : undefined}
              onClick={onNavigate}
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
                      layoutId={`${id}-active`}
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

const SIDEBAR_BG = 'bg-gradient-to-b from-ink via-[#0f1a3a] to-brand-950 text-white';

export function Layout() {
  const navigation = useNavigation();
  const location = useLocation();
  const { data: user } = useMe();
  const [collapsed, setCollapsed] = useState(
    () => typeof localStorage !== 'undefined' && localStorage.getItem('sidebar') === 'collapsed',
  );
  const [drawer, setDrawer] = useState(false);
  const items = NAV_ITEMS.filter(
    (item) => !item.permission || hasPermission(user, item.permission),
  );
  const section = location.pathname.split('/')[1] || 'dashboard';

  useEffect(() => {
    localStorage.setItem('sidebar', collapsed ? 'collapsed' : 'open');
  }, [collapsed]);
  useEffect(() => {
    if (!drawer) return undefined;
    const onKey = (e) => e.key === 'Escape' && setDrawer(false);
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [drawer]);

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 76 : 256 }}
        transition={{ type: 'spring', stiffness: 300, damping: 32 }}
        className={`sticky top-0 hidden h-screen shrink-0 flex-col overflow-hidden lg:flex ${SIDEBAR_BG}`}
      >
        <div className="px-5 pt-5 pb-3">
          <Brand collapsed={collapsed} />
        </div>
        <SideNav items={items} collapsed={collapsed} id="sidenav" />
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

      {/* Mobile drawer */}
      <AnimatePresence>
        {drawer && (
          <>
            <motion.div
              className="fixed inset-0 z-40 bg-slate-900/50 backdrop-blur-[2px] lg:hidden"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setDrawer(false)}
            />
            <motion.aside
              role="dialog"
              aria-modal="true"
              aria-label="Navigation"
              className={`fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col lg:hidden ${SIDEBAR_BG}`}
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'spring', stiffness: 340, damping: 34 }}
            >
              <div className="flex items-center justify-between px-5 pt-5 pb-3">
                <Brand />
                <button
                  type="button"
                  onClick={() => setDrawer(false)}
                  className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10"
                  aria-label="Close menu"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <SideNav
                items={items}
                collapsed={false}
                id="drawernav"
                onNavigate={() => setDrawer(false)}
              />
              {user && <UserMenu user={user} collapsed={false} />}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/85 backdrop-blur-md">
          <div className="flex items-center gap-3 px-4 py-2.5 sm:px-6">
            <button
              type="button"
              onClick={() => setDrawer(true)}
              className="-ml-1 rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="lg:hidden">
              <LogoMark className="h-8 w-8" />
            </div>
            <p className="flex min-w-0 flex-1 items-center gap-2 text-xs text-amber-900">
              <FlaskConical className="h-4 w-4 shrink-0 text-amber-500" aria-hidden="true" />
              <span className="truncate md:hidden">Synthetic and public data only</span>
              <span className="hidden md:inline">
                Use only public or synthetic documents. Text is sent to the Groq API. The app never
                sends anything to a regulator.
              </span>
            </p>
            <UsageMeter />
          </div>
          <div
            className={`h-0.5 bg-gradient-to-r from-brand-500 via-teal-400 to-brand-500 transition-opacity ${
              navigation.state === 'loading' ? 'animate-pulse-soft opacity-100' : 'opacity-0'
            }`}
            aria-hidden="true"
          />
        </header>
        <main
          className="flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:px-8"
          aria-busy={navigation.state === 'loading'}
        >
          <motion.div
            key={section}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            className="mx-auto max-w-7xl"
          >
            <Outlet />
          </motion.div>
        </main>
      </div>
    </div>
  );
}
