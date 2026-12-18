import { motion } from 'motion/react';
import { BookOpen, Quote, ShieldCheck } from 'lucide-react';
import { HeroIllustration, LogoMark } from '../assets/illustrations.jsx';

const POINTS = [
  { icon: BookOpen, text: 'Splits regulator letters into questions and finds the evidence' },
  { icon: Quote, text: 'Every claim cites an exact passage, checked by code' },
  { icon: ShieldCheck, text: 'People edit, approve and sign. Nothing is sent to a regulator' },
];

/**
 * Shared frame for sign-in and sign-up: a brand panel on wide screens (fits any height),
 * a centred card that scrolls on short or narrow screens.
 */
export function AuthLayout({ children }) {
  return (
    <div className="min-h-screen bg-slate-50 lg:grid lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <aside className="relative hidden overflow-hidden bg-gradient-to-br from-ink via-[#13245c] to-brand-800 text-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:justify-between lg:gap-6 lg:p-10 xl:p-12">
        <div className="pointer-events-none absolute -top-32 -left-24 h-96 w-96 rounded-full bg-brand-500/30 blur-3xl" />
        <div className="pointer-events-none absolute -right-24 bottom-0 h-96 w-96 animate-float rounded-full bg-teal-400/20 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <LogoMark className="h-10 w-10" />
          <span className="text-lg font-semibold">HA Question Copilot</span>
        </div>
        <div className="relative flex min-h-0 flex-1 flex-col justify-center">
          <motion.h2
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="max-w-md text-3xl leading-tight font-semibold xl:text-4xl"
          >
            Answer health authority questions with{' '}
            <span className="bg-gradient-to-r from-brand-200 to-teal-300 bg-clip-text text-transparent">
              evidence you can trace
            </span>
          </motion.h2>
          <div className="mt-6 min-h-0 [@media(max-height:700px)]:hidden">
            <HeroIllustration className="h-auto max-h-[38vh] w-full max-w-lg" />
          </div>
        </div>
        <div className="relative">
          <ul className="space-y-3 [@media(max-height:820px)]:hidden">
            {POINTS.map(({ icon: Icon, text }, i) => (
              <motion.li
                key={text}
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 0.4 + i * 0.12 }}
                className="flex items-center gap-3 text-sm text-slate-200"
              >
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white/10">
                  <Icon className="h-4 w-4 text-teal-300" aria-hidden="true" />
                </span>
                {text}
              </motion.li>
            ))}
          </ul>
          <p className="mt-6 text-xs text-slate-400">
            Runs locally. Synthetic and public data only.
          </p>
        </div>
      </aside>

      <main className="flex min-h-screen flex-col items-center justify-center px-4 py-10 sm:px-6">
        <div className="mb-6 flex items-center gap-3 lg:hidden">
          <LogoMark className="h-10 w-10" />
          <span className="text-lg font-semibold text-slate-900">HA Question Copilot</span>
        </div>
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
          className="w-full max-w-md"
        >
          {children}
        </motion.div>
        <p className="mt-6 text-center text-xs text-slate-400 lg:hidden">
          Runs locally. Synthetic and public data only.
        </p>
      </main>
    </div>
  );
}
