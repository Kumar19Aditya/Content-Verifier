import { useEffect, useState } from 'react';
import { Link, NavLink } from 'react-router';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, BookOpen, Menu, PlayCircle, X } from 'lucide-react';
import { LogoMark } from '../../assets/illustrations.jsx';
import { useMe } from '../../lib/auth.js';

const LINKS = [
  { to: '/docs', label: 'Docs', icon: BookOpen },
  { to: '/demo', label: 'Demo', icon: PlayCircle },
];

/**
 * Top bar for the public pages: logo, Docs, Demo, Log in, Register.
 * `tone="dark"` starts transparent over a dark hero and turns solid on scroll.
 */
export function PublicHeader({ tone = 'light' }) {
  const { data: user } = useMe();
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const dark = tone === 'dark' && !scrolled;
  const shell = dark
    ? 'bg-transparent text-white'
    : 'border-b border-slate-200/70 bg-white/80 text-slate-900 shadow-sm shadow-slate-900/[0.03] backdrop-blur-xl';
  const linkBase = dark
    ? 'text-slate-300 hover:text-white hover:bg-white/10'
    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100';
  const linkActive = dark ? 'text-white bg-white/10' : 'text-brand-700 bg-brand-50';

  return (
    <header className={`fixed inset-x-0 top-0 z-50 transition-colors duration-300 ${shell}`}>
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-6 px-4 sm:px-6 lg:px-8">
        <Link to="/welcome" className="flex items-center gap-2.5" aria-label="Home">
          <LogoMark className="h-9 w-9" />
          <span className="hidden text-[15px] font-semibold sm:inline">HA Question Copilot</span>
        </Link>

        <nav aria-label="Site" className="ml-2 hidden items-center gap-1 md:flex">
          {LINKS.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `rounded-lg px-3 py-2 text-sm font-medium transition ${isActive ? linkActive : linkBase}`
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="ml-auto hidden items-center gap-2 md:flex">
          {user ? (
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-brand-600/25 transition hover:bg-brand-500"
            >
              Open the app <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          ) : (
            <>
              <NavLink
                to="/login"
                className={({ isActive }) =>
                  `rounded-lg px-3.5 py-2 text-sm font-medium transition ${isActive ? linkActive : linkBase}`
                }
              >
                Log in
              </NavLink>
              <Link
                to="/register"
                className="group inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-brand-600 to-brand-500 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-brand-600/25 transition hover:shadow-brand-500/40"
              >
                Register
                <ArrowRight
                  className="h-4 w-4 transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className={`ml-auto rounded-lg p-2 md:hidden ${dark ? 'hover:bg-white/10' : 'hover:bg-slate-100'}`}
          aria-label={open ? 'Close menu' : 'Open menu'}
          aria-expanded={open}
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      <AnimatePresence>
        {open && (
          <motion.nav
            aria-label="Site menu"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden border-t border-slate-200 bg-white text-slate-800 md:hidden"
          >
            <div className="space-y-1 px-4 py-3">
              {LINKS.map(({ to, label, icon: Icon }) => (
                <Link
                  key={to}
                  to={to}
                  onClick={() => setOpen(false)}
                  className="flex items-center gap-3 rounded-lg px-3 py-2.5 font-medium hover:bg-slate-100"
                >
                  <Icon className="h-4 w-4 text-brand-600" aria-hidden="true" /> {label}
                </Link>
              ))}
              <div className="grid grid-cols-2 gap-2 pt-2">
                {user ? (
                  <Link
                    to="/"
                    className="col-span-2 rounded-lg bg-brand-600 px-3 py-2.5 text-center font-semibold text-white"
                  >
                    Open the app
                  </Link>
                ) : (
                  <>
                    <Link
                      to="/login"
                      onClick={() => setOpen(false)}
                      className="rounded-lg border border-slate-300 px-3 py-2.5 text-center font-medium"
                    >
                      Log in
                    </Link>
                    <Link
                      to="/register"
                      onClick={() => setOpen(false)}
                      className="rounded-lg bg-brand-600 px-3 py-2.5 text-center font-semibold text-white"
                    >
                      Register
                    </Link>
                  </>
                )}
              </div>
            </div>
          </motion.nav>
        )}
      </AnimatePresence>
    </header>
  );
}
