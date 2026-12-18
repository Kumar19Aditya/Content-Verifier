import { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { BookOpen, Quote, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router';
import { ArrowLeft } from 'lucide-react';
import { LogoMark } from '../assets/illustrations.jsx';
import { SignInScene, SignUpScene } from './auth/AuthScenes.jsx';

const POINTS = [
  { icon: BookOpen, text: 'Splits regulator letters into questions and finds the evidence' },
  { icon: Quote, text: 'Every claim cites an exact passage, checked by code' },
  { icon: ShieldCheck, text: 'People edit, approve and sign. Nothing is sent to a regulator' },
];

/** Slowly drifting colour glows behind the content. */
function Glows({ tones }) {
  const reduce = useReducedMotion();
  return tones.map((t, i) => (
    <motion.div
      key={i}
      aria-hidden="true"
      className={`pointer-events-none absolute rounded-full blur-3xl ${t.className}`}
      animate={reduce ? undefined : { x: [0, t.dx, 0], y: [0, t.dy, 0], scale: [1, 1.08, 1] }}
      transition={{ duration: t.duration, repeat: Infinity, ease: 'easeInOut' }}
    />
  ));
}

/** One feature line at a time, cycling, with a progress dot row. */
function RotatingPoints() {
  const reduce = useReducedMotion();
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (reduce) return undefined;
    const timer = setInterval(() => setIndex((i) => (i + 1) % POINTS.length), 3800);
    return () => clearInterval(timer);
  }, [reduce]);
  const { icon: Icon, text } = POINTS[index];
  return (
    <div className="mt-6 w-full max-w-md xl:mt-8 [@media(max-height:720px)]:mt-4">
      <div className="flex h-14 items-center justify-center">
        <AnimatePresence mode="wait">
          <motion.p
            key={text}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.35 }}
            className="flex items-center gap-3 rounded-xl bg-white/5 px-4 py-2.5 text-left text-sm text-slate-200 ring-1 ring-white/10 backdrop-blur-sm"
          >
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white/10 ring-1 ring-white/10">
              <Icon className="h-4 w-4 text-teal-300" aria-hidden="true" />
            </span>
            {text}
          </motion.p>
        </AnimatePresence>
      </div>
      <div className="mt-3 flex justify-center gap-1.5" role="tablist" aria-label="Features">
        {POINTS.map((p, i) => (
          <button
            key={p.text}
            type="button"
            role="tab"
            aria-selected={i === index}
            aria-label={p.text}
            onClick={() => setIndex(i)}
            className="group p-1"
          >
            <span
              className={`block h-1.5 rounded-full transition-all duration-500 ${
                i === index ? 'w-6 bg-teal-300' : 'w-1.5 bg-white/30 group-hover:bg-white/60'
              }`}
            />
          </button>
        ))}
      </div>
      {/* All points for screen readers, regardless of the animation. */}
      <ul className="sr-only">
        {POINTS.map((p) => (
          <li key={p.text}>{p.text}</li>
        ))}
      </ul>
    </div>
  );
}

const THEMES = {
  login: {
    panel: 'from-ink via-[#13245c] to-brand-800',
    glows: [
      {
        className: '-top-40 -left-32 h-[28rem] w-[28rem] bg-brand-500/30',
        dx: 60,
        dy: 40,
        duration: 18,
      },
      {
        className: '-right-32 -bottom-32 h-[30rem] w-[30rem] bg-sky-400/20',
        dx: -50,
        dy: -60,
        duration: 22,
      },
      { className: 'top-1/3 left-1/2 h-72 w-72 bg-indigo-400/15', dx: -40, dy: 50, duration: 16 },
    ],
    right: [
      { className: '-top-24 -right-24 h-80 w-80 bg-brand-200/40', dx: -30, dy: 30, duration: 20 },
      { className: '-bottom-24 -left-24 h-80 w-80 bg-sky-200/40', dx: 40, dy: -20, duration: 24 },
    ],
    eyebrow: 'Welcome back',
    title: 'Every answer, traced back to ',
    highlight: 'its source',
    gradient: 'from-brand-200 via-sky-200 to-teal-300',
    card: {
      initial: { opacity: 0, x: 32, filter: 'blur(6px)' },
      animate: { opacity: 1, x: 0, filter: 'blur(0px)' },
      transition: { duration: 0.6, ease: [0.22, 1, 0.36, 1] },
    },
  },
  register: {
    panel: 'from-[#03201f] via-[#0b3b3d] to-[#2e2a7a]',
    glows: [
      {
        className: '-top-40 -right-32 h-[28rem] w-[28rem] bg-teal-400/25',
        dx: -60,
        dy: 40,
        duration: 19,
      },
      {
        className: '-bottom-32 -left-32 h-[30rem] w-[30rem] bg-violet-500/25',
        dx: 50,
        dy: -50,
        duration: 23,
      },
      { className: 'top-1/2 left-1/3 h-72 w-72 bg-emerald-400/15', dx: 40, dy: -40, duration: 15 },
    ],
    right: [
      { className: '-top-24 -right-24 h-80 w-80 bg-teal-200/40', dx: -30, dy: 30, duration: 20 },
      {
        className: '-bottom-24 -left-24 h-80 w-80 bg-violet-200/40',
        dx: 40,
        dy: -20,
        duration: 24,
      },
    ],
    eyebrow: 'Join your team',
    title: 'From request to your first answer in ',
    highlight: 'four steps',
    gradient: 'from-teal-200 via-emerald-200 to-violet-200',
    card: {
      initial: { opacity: 0, y: 40, scale: 0.94 },
      animate: { opacity: 1, y: 0, scale: 1 },
      transition: { type: 'spring', stiffness: 180, damping: 20 },
    },
  },
};

function TopBar({ variant }) {
  const other =
    variant === 'login'
      ? { to: '/register', prompt: 'New here?', label: 'Register' }
      : { to: '/login', prompt: 'Have an account?', label: 'Log in' };
  return (
    <div className="relative flex w-full items-center justify-between gap-4 px-4 py-4 sm:px-6">
      <Link
        to="/welcome"
        className="group inline-flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-slate-900"
      >
        <span className="lg:hidden">
          <LogoMark className="h-8 w-8" />
        </span>
        <ArrowLeft
          className="hidden h-4 w-4 transition-transform group-hover:-translate-x-0.5 lg:block"
          aria-hidden="true"
        />
        <span className="hidden sm:inline">Home</span>
      </Link>
      <nav aria-label="Site" className="flex items-center gap-1 text-sm">
        <Link
          to="/docs"
          className="rounded-lg px-3 py-1.5 text-slate-600 hover:bg-white hover:text-slate-900"
        >
          Docs
        </Link>
        <Link
          to="/demo"
          className="rounded-lg px-3 py-1.5 text-slate-600 hover:bg-white hover:text-slate-900"
        >
          Demo
        </Link>
        <span className="ml-2 hidden text-slate-400 sm:inline">{other.prompt}</span>
        <Link
          to={other.to}
          className="rounded-lg px-3 py-1.5 font-semibold text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50"
        >
          {other.label}
        </Link>
      </nav>
    </div>
  );
}

/**
 * Shared frame for sign-in and sign-up. Each variant has its own colours, animation, and
 * entrance. Wide screens show a brand panel on the left; narrow screens show the form alone.
 */
export function AuthLayout({ variant = 'login', children }) {
  const theme = THEMES[variant];
  return (
    <div className="min-h-screen bg-slate-50 lg:grid lg:grid-cols-2">
      <aside
        className={`relative hidden overflow-hidden bg-gradient-to-br text-white lg:sticky lg:top-0 lg:flex lg:h-screen ${theme.panel}`}
      >
        <Glows tones={theme.glows} />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-[0.15] [background-image:radial-gradient(rgba(255,255,255,0.9)_1px,transparent_1px)] [background-size:22px_22px] [mask-image:radial-gradient(ellipse_at_center,black_30%,transparent_75%)]"
        />
        <div className="relative mx-auto flex h-full w-full max-w-2xl flex-col gap-6 px-10 py-8 xl:px-14 xl:py-10">
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
          >
            <Link to="/welcome" className="inline-flex items-center gap-3">
              <LogoMark className="h-10 w-10" />
              <span className="text-lg font-semibold">HA Question Copilot</span>
            </Link>
          </motion.div>

          <div className="flex min-h-0 flex-1 flex-col items-center justify-center text-center">
            <motion.p
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5 }}
              className="text-xs font-semibold tracking-[0.2em] text-white/60 uppercase"
            >
              {theme.eyebrow}
            </motion.p>
            <motion.h2
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.1 }}
              className="mt-3 max-w-lg text-3xl leading-tight font-semibold tracking-tight text-balance xl:text-4xl [@media(max-height:720px)]:text-2xl"
            >
              {theme.title}
              <span className={`bg-gradient-to-r bg-clip-text text-transparent ${theme.gradient}`}>
                {theme.highlight}
              </span>
            </motion.h2>
            <motion.div
              className="mt-8 flex w-full justify-center [@media(max-height:600px)]:hidden"
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.7, delay: 0.2 }}
            >
              {variant === 'login' ? <SignInScene /> : <SignUpScene />}
            </motion.div>
            {variant === 'login' && <RotatingPoints />}
          </div>

          <p className="text-center text-xs text-white/50 [@media(max-height:720px)]:hidden">
            Runs locally. Synthetic and public data only.
          </p>
        </div>
      </aside>

      <main className="relative flex min-h-screen flex-col items-center overflow-hidden">
        <Glows tones={theme.right} />
        <TopBar variant={variant} />
        <div className="relative flex w-full flex-1 flex-col items-center justify-center px-4 pt-4 pb-12 sm:px-6">
          <motion.div {...theme.card} className="relative w-full max-w-md">
            {children}
          </motion.div>
          <p className="relative mt-6 text-center text-xs text-slate-400 lg:hidden">
            Runs locally. Synthetic and public data only.
          </p>
        </div>
      </main>
    </div>
  );
}
