import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { AnimatePresence, animate, motion, useInView, useReducedMotion } from 'motion/react';
import {
  ArrowRight,
  BookOpen,
  CheckCheck,
  ClipboardCheck,
  FileSearch,
  FileStack,
  Gauge,
  History,
  Laptop,
  ListTree,
  PenLine,
  PlayCircle,
  Quote,
  Scale,
  ShieldCheck,
  Siren,
  UserCog,
  Users,
} from 'lucide-react';
import { PublicFooter } from '../components/public/PublicFooter.jsx';
import { PublicHeader } from '../components/public/PublicHeader.jsx';
import { Reveal } from '../components/public/Reveal.jsx';
import { ScenePlayer } from '../components/demo/ScenePlayer.jsx';

const WORDS = ['traceable', 'checked', 'cited', 'signed'];

function RotatingWord() {
  const reduce = useReducedMotion();
  const [i, setI] = useState(0);
  useEffect(() => {
    if (reduce) return undefined;
    const t = setInterval(() => setI((n) => (n + 1) % WORDS.length), 2400);
    return () => clearInterval(t);
  }, [reduce]);
  return (
    <span className="relative inline-grid align-bottom">
      <AnimatePresence initial={false}>
        <motion.span
          key={WORDS[i]}
          initial={{ opacity: 0, y: '0.5em', filter: 'blur(6px)' }}
          animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
          exit={{ opacity: 0, y: '-0.5em', filter: 'blur(6px)' }}
          transition={{ duration: 0.45 }}
          className="bg-gradient-to-r from-sky-300 via-brand-200 to-teal-300 bg-clip-text text-transparent [grid-area:1/1]"
        >
          {WORDS[i]}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}

function CountUp({ to, suffix = '' }) {
  const ref = useRef(null);
  const inView = useInView(ref, { once: true });
  const [value, setValue] = useState(0);
  useEffect(() => {
    if (!inView) return undefined;
    const controls = animate(0, to, { duration: 1.6, ease: 'easeOut', onUpdate: setValue });
    return () => controls.stop();
  }, [inView, to]);
  return (
    <span ref={ref} className="tabular-nums">
      {Math.round(value)}
      {suffix}
    </span>
  );
}

const METRICS = [
  { value: 100, suffix: '%', label: 'of questions found when splitting test letters' },
  { value: 97, suffix: '%', label: 'of the right passages found in the top 10 results' },
  { value: 100, suffix: '%', label: 'of planted contradictions caught' },
  { value: 90, suffix: '%', label: 'of unanswerable questions refused instead of guessed' },
];

const STEPS = [
  { icon: FileStack, title: 'Add documents', text: 'Upload your PDFs and Word files once.' },
  { icon: ListTree, title: 'Split the letter', text: 'Each regulator question gets its own card.' },
  { icon: PenLine, title: 'Draft with sources', text: 'Answers arrive with checked citations.' },
  { icon: ClipboardCheck, title: 'Review and sign', text: 'People approve. Everything is logged.' },
];

const FEATURES = [
  {
    icon: ListTree,
    title: 'Letter splitting',
    text: 'Turns a long letter from a health authority into a clean list of questions, each tagged by topic.',
    tone: 'from-sky-500/15 to-sky-500/0 text-sky-600',
  },
  {
    icon: FileSearch,
    title: 'Evidence search',
    text: 'Finds the passages that answer a question, by meaning and by exact words, across all your documents.',
    tone: 'from-brand-500/15 to-brand-500/0 text-brand-600',
  },
  {
    icon: Quote,
    title: 'Cited drafts',
    text: 'Every sentence points to its source. Click a citation to see the exact passage and page.',
    tone: 'from-violet-500/15 to-violet-500/0 text-violet-600',
  },
  {
    icon: CheckCheck,
    title: 'Checked by code',
    text: 'The app itself confirms every quote and number appears in the cited source. AI is not trusted to check AI.',
    tone: 'from-emerald-500/15 to-emerald-500/0 text-emerald-600',
  },
  {
    icon: Scale,
    title: 'Contradiction alerts',
    text: 'Spots when two documents disagree, and blocks approval of affected answers until someone resolves it.',
    tone: 'from-red-500/15 to-red-500/0 text-red-600',
  },
  {
    icon: History,
    title: 'Tamper-evident audit log',
    text: 'Every change, approval, and signature is recorded in a chain that shows if anything was altered.',
    tone: 'from-amber-500/15 to-amber-500/0 text-amber-600',
  },
];

const RULES = [
  { icon: Siren, text: 'Weak evidence gives “not enough evidence”, never a guess.' },
  { icon: UserCog, text: 'Only people can change a status, approve, or sign.' },
  { icon: ShieldCheck, text: 'Instructions hidden inside uploaded files are ignored.' },
  { icon: Laptop, text: 'Runs on your computer. Nothing is ever sent to a regulator.' },
  { icon: Gauge, text: 'Stays inside the free AI usage limits and waits when they are reached.' },
];

const ROLES = [
  {
    name: 'Coordinator',
    text: 'Uploads documents and letters, checks the questions, assigns them.',
  },
  {
    name: 'Expert',
    text: 'Drafts answers, edits them, resolves contradictions, sends for review.',
  },
  {
    name: 'Approver',
    text: 'Reviews answers, approves or returns them, and signs electronically.',
  },
  { name: 'Admin', text: 'Approves new accounts, sets roles, and reads the audit log.' },
];

function Hero() {
  return (
    <section className="relative isolate overflow-hidden bg-ink pt-16 text-white">
      <div aria-hidden="true" className="absolute inset-0 -z-10">
        <div className="absolute inset-0 bg-gradient-to-br from-ink via-[#101c4a] to-brand-950" />
        <motion.div
          className="absolute -top-40 -left-40 h-[36rem] w-[36rem] rounded-full bg-brand-600/30 blur-3xl"
          animate={{ x: [0, 80, 0], y: [0, 40, 0] }}
          transition={{ duration: 20, repeat: Infinity, ease: 'easeInOut' }}
        />
        <motion.div
          className="absolute top-20 -right-40 h-[32rem] w-[32rem] rounded-full bg-teal-400/20 blur-3xl"
          animate={{ x: [0, -60, 0], y: [0, 60, 0] }}
          transition={{ duration: 24, repeat: Infinity, ease: 'easeInOut' }}
        />
        <div className="absolute inset-0 opacity-[0.12] [background-image:linear-gradient(rgba(255,255,255,.6)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,.6)_1px,transparent_1px)] [background-size:48px_48px] [mask-image:radial-gradient(ellipse_at_top,black_20%,transparent_70%)]" />
      </div>
      <div className="mx-auto grid max-w-7xl gap-12 px-4 pt-10 pb-24 sm:px-6 lg:px-8 lg:pt-12 lg:pb-24 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] xl:items-center xl:gap-14">
        <div>
          <motion.span
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-teal-200 ring-1 ring-white/15 backdrop-blur"
          >
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-teal-300 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-teal-300" />
            </span>
            Runs privately on your computer
          </motion.span>
          <motion.h1
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.1 }}
            className="mt-5 max-w-2xl text-4xl leading-[1.1] font-semibold tracking-tight sm:text-5xl xl:text-[2.85rem] 2xl:text-[3.25rem]"
          >
            <span className="xl:block">Answer health authority</span>{' '}
            <span className="xl:block">questions with evidence</span>{' '}
            <span className="whitespace-nowrap">
              that is <RotatingWord />
            </span>
          </motion.h1>
          <motion.p
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.2 }}
            className="mt-5 max-w-xl text-lg leading-relaxed text-slate-300"
          >
            HA Question Copilot reads a regulator’s letter, finds the proof in your own documents,
            and drafts answers where every sentence shows its source. People stay in charge of every
            decision.
          </motion.p>
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.3 }}
            className="mt-8 flex flex-wrap gap-3"
          >
            <Link
              to="/demo"
              className="group inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 font-semibold text-ink shadow-xl shadow-black/20 transition hover:bg-slate-100"
            >
              <PlayCircle className="h-5 w-5 text-brand-600" aria-hidden="true" /> Watch the demo
            </Link>
            <Link
              to="/register"
              className="group inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-brand-600 to-brand-500 px-5 py-3 font-semibold text-white shadow-xl shadow-brand-600/30 transition hover:shadow-brand-500/50"
            >
              Get started
              <ArrowRight
                className="h-4 w-4 transition-transform group-hover:translate-x-1"
                aria-hidden="true"
              />
            </Link>
            <Link
              to="/docs"
              className="inline-flex items-center gap-2 rounded-xl px-4 py-3 font-semibold text-slate-200 ring-1 ring-white/20 transition hover:bg-white/10"
            >
              <BookOpen className="h-4 w-4" aria-hidden="true" /> Read the docs
            </Link>
          </motion.div>
        </div>
        <motion.div
          initial={{ opacity: 0, y: 30, rotateX: 8 }}
          animate={{ opacity: 1, y: 0, rotateX: 0 }}
          transition={{ duration: 0.9, delay: 0.25, ease: [0.22, 1, 0.36, 1] }}
          className="relative mx-auto w-full max-w-2xl [perspective:1200px] xl:max-w-none"
        >
          <div
            aria-hidden="true"
            className="absolute -inset-6 rounded-[2rem] bg-gradient-to-tr from-brand-500/40 via-sky-400/20 to-teal-400/30 blur-2xl"
          />
          <div className="relative">
            <ScenePlayer compact />
          </div>
        </motion.div>
      </div>
      <div
        aria-hidden="true"
        className="absolute inset-x-0 bottom-0 h-24 bg-gradient-to-b from-transparent to-slate-50/5"
      />
    </section>
  );
}

function Metrics() {
  return (
    <section className="relative -mt-10 px-4 sm:px-6 lg:px-8">
      <Reveal className="mx-auto grid max-w-6xl grid-cols-2 gap-px overflow-hidden rounded-2xl bg-slate-200 shadow-xl ring-1 shadow-slate-900/5 ring-slate-200 lg:grid-cols-4">
        {METRICS.map((m) => (
          <div key={m.label} className="bg-white p-6">
            <p className="text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
              <CountUp to={m.value} suffix={m.suffix} />
            </p>
            <p className="mt-2 text-sm text-slate-600">{m.label}</p>
          </div>
        ))}
      </Reveal>
      <p className="mt-3 text-center text-xs text-slate-400">
        Measured on the app’s synthetic test set. Your results will depend on your documents.
      </p>
    </section>
  );
}

function HowItWorks() {
  const ref = useRef(null);
  const inView = useInView(ref, { once: true, margin: '-100px' });
  return (
    <section className="mx-auto max-w-7xl px-4 py-24 sm:px-6 lg:px-8">
      <Reveal className="mx-auto max-w-2xl text-center">
        <p className="text-sm font-semibold tracking-wide text-brand-600 uppercase">How it works</p>
        <h2 className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
          From letter to signed answer in four steps
        </h2>
      </Reveal>
      <div ref={ref} className="relative mt-16 grid gap-10 md:grid-cols-4 md:gap-6">
        <div className="absolute top-7 right-[12%] left-[12%] hidden h-0.5 bg-slate-200 md:block">
          <motion.div
            className="h-full origin-left bg-gradient-to-r from-brand-500 via-sky-400 to-teal-400"
            initial={{ scaleX: 0 }}
            animate={{ scaleX: inView ? 1 : 0 }}
            transition={{ duration: 1.6, ease: 'easeInOut' }}
          />
        </div>
        {STEPS.map((s, i) => (
          <motion.div
            key={s.title}
            initial={{ opacity: 0, y: 20 }}
            animate={inView ? { opacity: 1, y: 0 } : {}}
            transition={{ delay: 0.2 + i * 0.3, duration: 0.5 }}
            className="relative text-center"
          >
            <span className="relative mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-white text-brand-600 shadow-lg ring-1 shadow-brand-900/10 ring-slate-200">
              <s.icon className="h-6 w-6" aria-hidden="true" />
              <span className="absolute -top-2 -right-2 grid h-6 w-6 place-items-center rounded-full bg-brand-600 text-xs font-bold text-white">
                {i + 1}
              </span>
            </span>
            <h3 className="mt-5 font-semibold text-slate-900">{s.title}</h3>
            <p className="mt-1 text-sm text-slate-600">{s.text}</p>
          </motion.div>
        ))}
      </div>
    </section>
  );
}

function Features() {
  return (
    <section className="bg-white py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <Reveal className="mx-auto max-w-2xl text-center">
          <p className="text-sm font-semibold tracking-wide text-brand-600 uppercase">Features</p>
          <h2 className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
            Everything you need to answer with confidence
          </h2>
        </Reveal>
        <div className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f, i) => (
            <Reveal key={f.title} delay={(i % 3) * 0.1}>
              <motion.div
                whileHover={{ y: -6 }}
                transition={{ type: 'spring', stiffness: 300, damping: 20 }}
                className="group relative h-full overflow-hidden rounded-2xl border border-slate-200 bg-white p-6 transition-shadow hover:shadow-xl hover:shadow-slate-900/5"
              >
                <div
                  aria-hidden="true"
                  className={`absolute -top-16 -right-16 h-40 w-40 rounded-full bg-gradient-to-br opacity-0 blur-2xl transition-opacity duration-500 group-hover:opacity-100 ${f.tone}`}
                />
                <span
                  className={`relative grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br ${f.tone}`}
                >
                  <f.icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="relative mt-5 text-lg font-semibold text-slate-900">{f.title}</h3>
                <p className="relative mt-2 text-sm leading-relaxed text-slate-600">{f.text}</p>
              </motion.div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

function Safety() {
  return (
    <section className="relative overflow-hidden bg-ink py-24 text-white">
      <div
        aria-hidden="true"
        className="absolute top-1/2 left-1/4 h-96 w-96 -translate-y-1/2 rounded-full bg-brand-600/25 blur-3xl"
      />
      <div className="relative mx-auto grid max-w-7xl gap-14 px-4 sm:px-6 lg:grid-cols-2 lg:items-center lg:px-8">
        <Reveal>
          <p className="text-sm font-semibold tracking-wide text-teal-300 uppercase">
            Built for regulated work
          </p>
          <h2 className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
            Rules the app never breaks
          </h2>
          <p className="mt-4 max-w-lg text-slate-300">
            The AI helps with reading and writing. Decisions stay with people, and the app checks
            the AI’s work with ordinary code.
          </p>
          <div className="relative mt-10 hidden h-40 w-40 lg:block" aria-hidden="true">
            <motion.div
              className="absolute inset-0 rounded-full border border-teal-300/30"
              animate={{ scale: [1, 1.35], opacity: [0.6, 0] }}
              transition={{ duration: 2.4, repeat: Infinity }}
            />
            <motion.div
              className="absolute inset-0 rounded-full border border-teal-300/30"
              animate={{ scale: [1, 1.35], opacity: [0.6, 0] }}
              transition={{ duration: 2.4, repeat: Infinity, delay: 1.2 }}
            />
            <span className="absolute inset-0 grid place-items-center rounded-full bg-gradient-to-br from-brand-500 to-teal-400 shadow-2xl shadow-teal-500/30">
              <ShieldCheck className="h-16 w-16 text-white" />
            </span>
          </div>
        </Reveal>
        <ul className="space-y-3">
          {RULES.map((r, i) => (
            <Reveal as="li" key={r.text} delay={i * 0.08}>
              <div className="flex items-center gap-4 rounded-2xl bg-white/5 p-4 ring-1 ring-white/10 backdrop-blur transition hover:bg-white/10">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-teal-400/15 text-teal-300">
                  <r.icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <span className="text-slate-200">{r.text}</span>
              </div>
            </Reveal>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Roles() {
  return (
    <section className="mx-auto max-w-7xl px-4 py-24 sm:px-6 lg:px-8">
      <Reveal className="mx-auto max-w-2xl text-center">
        <p className="text-sm font-semibold tracking-wide text-brand-600 uppercase">Teamwork</p>
        <h2 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
          Four roles, one clear process
        </h2>
      </Reveal>
      <div className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {ROLES.map((r, i) => (
          <Reveal key={r.name} delay={i * 0.08}>
            <div className="h-full rounded-2xl border border-slate-200 bg-white p-6">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-gradient-to-br from-brand-500 to-teal-400 text-white">
                <Users className="h-5 w-5" aria-hidden="true" />
              </span>
              <h3 className="mt-4 font-semibold text-slate-900">{r.name}</h3>
              <p className="mt-1 text-sm text-slate-600">{r.text}</p>
            </div>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

function CallToAction() {
  return (
    <section className="px-4 pb-24 sm:px-6 lg:px-8">
      <Reveal className="relative mx-auto max-w-6xl overflow-hidden rounded-3xl bg-gradient-to-br from-brand-700 via-brand-600 to-teal-600 p-10 text-center text-white shadow-2xl shadow-brand-900/20 sm:p-14">
        <motion.div
          aria-hidden="true"
          className="absolute -top-24 -right-24 h-72 w-72 rounded-full bg-white/15 blur-2xl"
          animate={{ scale: [1, 1.2, 1] }}
          transition={{ duration: 8, repeat: Infinity }}
        />
        <h2 className="relative text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
          Spend your time on judgement, not on searching
        </h2>
        <p className="relative mx-auto mt-4 max-w-xl text-brand-100">
          Request an account. An administrator will approve it and give you the right role.
        </p>
        <div className="relative mt-8 flex flex-wrap justify-center gap-3">
          <Link
            to="/register"
            className="inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3 font-semibold text-brand-700 shadow-lg transition hover:bg-brand-50"
          >
            Create an account <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
          <Link
            to="/login"
            className="inline-flex items-center gap-2 rounded-xl px-6 py-3 font-semibold text-white ring-1 ring-white/40 transition hover:bg-white/10"
          >
            I already have one
          </Link>
        </div>
      </Reveal>
    </section>
  );
}

export function LandingPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicHeader tone="dark" />
      <main>
        <Hero />
        <Metrics />
        <HowItWorks />
        <Features />
        <Safety />
        <Roles />
        <CallToAction />
      </main>
      <PublicFooter />
    </div>
  );
}
