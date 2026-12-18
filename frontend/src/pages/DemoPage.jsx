import { Link } from 'react-router';
import { motion } from 'motion/react';
import { ArrowRight, BookOpen, Sparkles } from 'lucide-react';
import { PublicFooter } from '../components/public/PublicFooter.jsx';
import { PublicHeader } from '../components/public/PublicHeader.jsx';
import { ScenePlayer } from '../components/demo/ScenePlayer.jsx';

export function DemoPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicHeader />
      <main className="relative overflow-hidden pt-16">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-40 left-1/2 h-[36rem] w-[60rem] -translate-x-1/2 rounded-full bg-gradient-to-r from-brand-200/50 via-sky-100/60 to-teal-100/50 blur-3xl"
        />
        <section className="relative mx-auto max-w-7xl px-4 pt-14 pb-20 sm:px-6 lg:px-8">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="mx-auto max-w-2xl text-center"
          >
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 text-xs font-semibold text-brand-700 shadow-sm ring-1 ring-brand-100">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> Interactive demo
            </span>
            <h1 className="mt-4 text-4xl font-semibold tracking-tight text-balance text-slate-900 sm:text-5xl">
              See how a regulator’s question becomes a signed answer
            </h1>
            <p className="mt-4 text-lg text-slate-600">
              Six steps, played automatically. Click any step to jump to it, or pause to look
              closer. No account needed.
            </p>
          </motion.div>
          <div className="mt-14">
            <ScenePlayer />
          </div>
        </section>
        <section className="relative border-t border-slate-200 bg-white">
          <div className="mx-auto flex max-w-7xl flex-col items-center gap-6 px-4 py-14 text-center sm:px-6 lg:px-8">
            <h2 className="text-2xl font-semibold tracking-tight">Ready to try it for real?</h2>
            <div className="flex flex-wrap justify-center gap-3">
              <Link
                to="/register"
                className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 font-semibold text-white shadow-lg shadow-brand-600/25 transition hover:bg-brand-500"
              >
                Request an account <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <Link
                to="/docs"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-5 py-3 font-semibold text-slate-800 transition hover:bg-slate-50"
              >
                <BookOpen className="h-4 w-4" aria-hidden="true" /> Read the guide
              </Link>
            </div>
          </div>
        </section>
      </main>
      <PublicFooter />
    </div>
  );
}
