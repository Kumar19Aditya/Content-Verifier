import { useEffect, useState } from 'react';
import { motion } from 'motion/react';
import {
  AlertTriangle,
  CircleCheck,
  FileText,
  Hash,
  Lock,
  MousePointer2,
  Search,
  ShieldCheck,
  UploadCloud,
} from 'lucide-react';

/* Pretend app screens that play a short animation when they mount. They are pictures,
   so they are hidden from screen readers; each scene has a written caption elsewhere. */

const ease = [0.22, 1, 0.36, 1];

export function Typewriter({ text, speed = 32, delay = 0, className = '', caret = true }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    let interval;
    let count = 0;
    const start = setTimeout(() => {
      interval = setInterval(() => {
        count += 1;
        setShown(count);
        if (count >= text.length) clearInterval(interval);
      }, speed);
    }, delay);
    return () => {
      clearTimeout(start);
      clearInterval(interval);
    };
  }, [text, speed, delay]);
  return (
    <span className={className}>
      {text.slice(0, shown)}
      {caret && shown < text.length && (
        <span className="ml-px inline-block h-[1em] w-[2px] translate-y-[2px] animate-pulse bg-brand-500" />
      )}
    </span>
  );
}

/** A browser-like frame around a scene. */
export function DemoWindow({
  title,
  children,
  className = '',
  bodyClass = 'h-[340px] sm:h-[380px]',
}) {
  return (
    <div
      aria-hidden="true"
      className={`overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-2xl shadow-brand-950/20 ${className}`}
    >
      <div className="flex items-center gap-2 border-b border-slate-100 bg-slate-50/90 px-4 py-2.5">
        <span className="h-2.5 w-2.5 rounded-full bg-red-400" />
        <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
        <span className="ml-3 flex-1 truncate rounded-md bg-white px-3 py-1 text-[11px] text-slate-400 ring-1 ring-slate-200">
          localhost:5173 / {title}
        </span>
      </div>
      <div
        className={`relative overflow-hidden bg-gradient-to-b from-white to-slate-50/80 p-5 ${bodyClass}`}
      >
        {children}
      </div>
    </div>
  );
}

function Pop({ delay = 0, children, className = '', from = { opacity: 0, y: 12 } }) {
  return (
    <motion.div
      initial={from}
      animate={{ opacity: 1, x: 0, y: 0, scale: 1 }}
      transition={{ duration: 0.5, delay, ease }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/* 1. Upload documents */
const FILES = [
  { name: 'Stability_report_EXB.pdf', passages: 142 },
  { name: 'Module_3.2.P.8_shelf_life.docx', passages: 61 },
  { name: 'Clinical_study_EXB-201.pdf', passages: 208 },
];

export function UploadScene() {
  return (
    <div className="flex h-full flex-col gap-4">
      <motion.div
        initial={{ borderColor: '#cbd5e1' }}
        animate={{ borderColor: ['#cbd5e1', '#3b66f5', '#cbd5e1'] }}
        transition={{ duration: 1.6, delay: 0.6 }}
        className="relative flex items-center gap-4 rounded-xl border-2 border-dashed bg-brand-50/40 p-4"
      >
        <span className="grid h-11 w-11 place-items-center rounded-xl bg-brand-100 text-brand-600">
          <UploadCloud className="h-5 w-5" />
        </span>
        <div>
          <p className="text-sm font-semibold text-slate-800">Drop PDF or Word files</p>
          <p className="text-xs text-slate-500">Stability, clinical, and quality documents</p>
        </div>
        <motion.span
          className="absolute"
          initial={{ left: '90%', top: '160%', opacity: 0 }}
          animate={{ left: '55%', top: '40%', opacity: [0, 1, 1, 0] }}
          transition={{ duration: 1.4, delay: 0.1, ease }}
        >
          <MousePointer2 className="h-5 w-5 fill-slate-900 text-white drop-shadow" />
        </motion.span>
      </motion.div>
      <div className="space-y-2.5">
        {FILES.map((f, i) => (
          <Pop key={f.name} delay={1 + i * 0.45} from={{ opacity: 0, y: -18 }}>
            <div className="rounded-xl border border-slate-200 bg-white p-3">
              <div className="flex items-center gap-3">
                <FileText className="h-4 w-4 shrink-0 text-brand-500" />
                <p className="min-w-0 flex-1 truncate text-xs font-medium text-slate-700">
                  {f.name}
                </p>
                <motion.span
                  initial={{ opacity: 0, scale: 0.6 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 2.9 + i * 0.45, type: 'spring' }}
                  className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700"
                >
                  <CircleCheck className="h-3 w-3" /> Indexed · {f.passages} passages
                </motion.span>
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100">
                <motion.div
                  className="h-full rounded-full bg-gradient-to-r from-brand-500 to-teal-400"
                  initial={{ width: '0%' }}
                  animate={{ width: '100%' }}
                  transition={{ duration: 1.5, delay: 1.3 + i * 0.45, ease: 'easeInOut' }}
                />
              </div>
            </div>
          </Pop>
        ))}
      </div>
    </div>
  );
}

/* 2. Split a regulator letter into questions */
const QUESTIONS = [
  {
    n: 'Q1',
    text: 'Justify the proposed 24-month shelf life.',
    topic: 'Quality',
    tone: 'bg-sky-100 text-sky-700',
  },
  {
    n: 'Q2',
    text: 'Provide the dissolution method validation.',
    topic: 'Quality',
    tone: 'bg-sky-100 text-sky-700',
  },
  {
    n: 'Q3',
    text: 'Explain the liver enzyme cases in EXB-201.',
    topic: 'Clinical',
    tone: 'bg-violet-100 text-violet-700',
  },
  {
    n: 'Q4',
    text: 'Update the label warnings section.',
    topic: 'Labeling',
    tone: 'bg-emerald-100 text-emerald-700',
  },
];

export function SplitScene() {
  return (
    <div className="grid grid-cols-[0.8fr_1.2fr] items-start gap-4">
      <Pop className="relative overflow-hidden rounded-xl border border-slate-200 bg-white p-4">
        <p className="text-[10px] font-bold tracking-wider text-slate-400 uppercase">
          Regulator letter
        </p>
        <div className="mt-3 space-y-2">
          {Array.from({ length: 12 }).map((_, i) => (
            <motion.div
              key={i}
              className="h-1.5 rounded-full"
              style={{ width: `${55 + ((i * 37) % 45)}%` }}
              initial={{ backgroundColor: '#e2e8f0' }}
              animate={{ backgroundColor: [1, 4, 7, 10].includes(i) ? '#fcd34d' : '#e2e8f0' }}
              transition={{ delay: 0.8 + i * 0.18, duration: 0.3 }}
            />
          ))}
        </div>
        <motion.div
          className="absolute inset-x-0 h-10 bg-gradient-to-b from-transparent via-brand-400/25 to-transparent"
          initial={{ top: '-15%' }}
          animate={{ top: '110%' }}
          transition={{ duration: 2.4, delay: 0.6, ease: 'linear' }}
        />
      </Pop>
      <div className="space-y-2.5">
        {QUESTIONS.map((q, i) => (
          <Pop key={q.n} delay={1.4 + i * 0.5} from={{ opacity: 0, x: -40 }}>
            <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-brand-600 text-[11px] font-bold text-white">
                {q.n}
              </span>
              <div className="min-w-0">
                <p className="truncate text-xs font-medium text-slate-800">{q.text}</p>
                <span
                  className={`mt-1 inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold ${q.tone}`}
                >
                  {q.topic}
                </span>
              </div>
            </div>
          </Pop>
        ))}
      </div>
    </div>
  );
}

/* 3. Find evidence */
const RESULTS = [
  {
    src: 'Stability_report_EXB.pdf · p. 12',
    text: '…all batches remained within specification through 24 months at 25 °C…',
    score: 94,
  },
  {
    src: 'Module_3.2.P.8_shelf_life.docx · §2',
    text: '…a shelf life of 24 months is proposed based on real-time data…',
    score: 81,
  },
  {
    src: 'Stability_report_EXB.pdf · p. 15',
    text: '…no significant change was observed under accelerated conditions…',
    score: 66,
  },
];

export function SearchScene() {
  return (
    <div className="flex h-full flex-col gap-3">
      <Pop className="flex items-center gap-3 rounded-xl border-2 border-brand-200 bg-white px-4 py-3 shadow-sm">
        <Search className="h-4 w-4 text-brand-500" />
        <Typewriter
          text="shelf life 24 months stability data"
          delay={400}
          className="text-sm text-slate-800"
        />
      </Pop>
      {RESULTS.map((r, i) => (
        <Pop key={r.src} delay={1.9 + i * 0.4}>
          <div className="rounded-xl border border-slate-200 bg-white p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="truncate text-[11px] font-semibold text-brand-700">{r.src}</p>
              <span className="text-[10px] font-semibold text-slate-500 tabular-nums">
                {r.score}%
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-600">{r.text}</p>
            <div className="mt-2 h-1 overflow-hidden rounded-full bg-slate-100">
              <motion.div
                className="h-full rounded-full bg-brand-500"
                initial={{ width: 0 }}
                animate={{ width: `${r.score}%` }}
                transition={{ duration: 0.9, delay: 2.2 + i * 0.4, ease }}
              />
            </div>
          </div>
        </Pop>
      ))}
    </div>
  );
}

/* 4. Draft an answer with checked citations */
const CHECKS = [
  { ok: true, text: 'Quote found word-for-word in the source', delay: 3.2 },
  { ok: true, text: 'Number "24 months" matches the source', delay: 3.8 },
  { ok: false, text: 'One claim has no evidence: marked, not guessed', delay: 4.4 },
];

export function DraftScene() {
  return (
    <div className="grid h-full gap-4 sm:grid-cols-[1.25fr_0.75fr]">
      <Pop className="rounded-xl border border-slate-200 bg-white p-4">
        <p className="text-[10px] font-bold tracking-wider text-slate-400 uppercase">
          Draft answer · Q1
        </p>
        <p className="mt-3 text-[13px] leading-relaxed text-slate-700">
          <Typewriter
            speed={22}
            delay={300}
            caret={false}
            text="The proposed 24-month shelf life is supported by real-time stability data. All batches remained within specification through 24 months at 25 °C "
          />
          <motion.sup
            initial={{ opacity: 0, scale: 0 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: 3.6, type: 'spring' }}
            className="ml-0.5 inline-block rounded bg-brand-100 px-1 text-[10px] font-bold text-brand-700"
          >
            1
          </motion.sup>
          <motion.sup
            initial={{ opacity: 0, scale: 0 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: 3.8, type: 'spring' }}
            className="ml-0.5 inline-block rounded bg-brand-100 px-1 text-[10px] font-bold text-brand-700"
          >
            2
          </motion.sup>
        </p>
        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 4.6 }}
          className="mt-3 rounded-lg bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800 ring-1 ring-amber-200"
        >
          Photostability: not enough evidence in the documents.
        </motion.p>
      </Pop>
      <div className="space-y-2.5">
        <Pop delay={2.8}>
          <p className="text-[10px] font-bold tracking-wider text-slate-400 uppercase">
            Automatic checks
          </p>
        </Pop>
        {CHECKS.map((c) => (
          <Pop key={c.text} delay={c.delay} from={{ opacity: 0, x: 24 }}>
            <div
              className={`flex items-start gap-2 rounded-xl p-2.5 text-[11px] ring-1 ${
                c.ok
                  ? 'bg-emerald-50 text-emerald-800 ring-emerald-200'
                  : 'bg-amber-50 text-amber-800 ring-amber-200'
              }`}
            >
              {c.ok ? (
                <CircleCheck className="mt-px h-3.5 w-3.5 shrink-0" />
              ) : (
                <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0" />
              )}
              {c.text}
            </div>
          </Pop>
        ))}
      </div>
    </div>
  );
}

/* 5. Contradictions */
export function ConflictScene() {
  return (
    <div className="flex h-full flex-col">
      <div className="relative grid flex-1 grid-cols-2 items-center gap-16">
        <Pop
          from={{ opacity: 0, x: -30 }}
          className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <p className="text-[10px] font-semibold text-slate-400">Stability_report_EXB.pdf</p>
          <p className="mt-2 text-sm text-slate-700">
            Shelf life: <strong className="text-slate-900">24 months</strong>
          </p>
        </Pop>
        <Pop
          from={{ opacity: 0, x: 30 }}
          delay={0.3}
          className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <p className="text-[10px] font-semibold text-slate-400">Module_3.2.P.8_shelf_life.docx</p>
          <p className="mt-2 text-sm text-slate-700">
            Shelf life: <strong className="text-slate-900">18 months</strong>
          </p>
        </Pop>
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
        >
          <motion.path
            d="M 44 50 Q 50 30 56 50"
            stroke="#ef4444"
            strokeWidth="0.8"
            strokeDasharray="2 1.5"
            fill="none"
            initial={{ pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ delay: 1.1, duration: 0.8 }}
          />
        </svg>
        <motion.span
          initial={{ opacity: 0, scale: 0.4 }}
          animate={{ opacity: 1, scale: 1, rotate: [0, -6, 6, -3, 0] }}
          transition={{ delay: 1.9, duration: 0.6 }}
          className="absolute top-[18%] left-1/2 inline-flex -translate-x-1/2 items-center gap-1 rounded-full bg-red-600 px-2.5 py-1 text-[10px] font-bold whitespace-nowrap text-white shadow-lg shadow-red-600/30"
        >
          <AlertTriangle className="h-3 w-3" /> Serious contradiction
        </motion.span>
      </div>
      <Pop
        delay={2.6}
        className="rounded-xl bg-red-50 p-3 text-xs text-red-800 ring-1 ring-red-200"
      >
        <Lock className="mr-1.5 inline h-3.5 w-3.5" />
        Approval of Q1 is blocked until someone decides which value is right.
      </Pop>
      <Pop
        delay={4.2}
        className="mt-2 rounded-xl bg-emerald-50 p-3 text-xs text-emerald-800 ring-1 ring-emerald-200"
      >
        <CircleCheck className="mr-1.5 inline h-3.5 w-3.5" />
        Resolved by Erin Expert: “18 months is from the superseded 2024 version.”
      </Pop>
    </div>
  );
}

/* 6. Review, approve, and sign */
const STAGES = ['New', 'Assigned', 'Drafting', 'In review', 'Pending approval', 'Approved'];

export function SignScene() {
  const [stage, setStage] = useState(1);
  useEffect(() => {
    const timers = [2, 3, 4, 5].map((s, i) => setTimeout(() => setStage(s), 500 + i * 550));
    const done = setTimeout(() => setStage(5), 4600);
    return () => [...timers, done].forEach(clearTimeout);
  }, []);
  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-wrap items-center gap-1.5">
        {STAGES.map((s, i) => (
          <motion.span
            key={s}
            animate={{
              backgroundColor: i <= stage ? (i === 5 ? '#059669' : '#2547ea') : '#f1f5f9',
              color: i <= stage ? '#ffffff' : '#64748b',
              scale: i === stage ? 1.06 : 1,
            }}
            transition={{ duration: 0.3 }}
            className="rounded-full px-2.5 py-1 text-[10px] font-semibold"
          >
            {s}
          </motion.span>
        ))}
      </div>
      <div className="grid flex-1 gap-4 sm:grid-cols-2">
        <Pop delay={2.6} className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-[10px] font-bold tracking-wider text-slate-400 uppercase">
            Electronic signature
          </p>
          <p className="mt-2 text-xs text-slate-600">
            Signing as <strong>Avery Approver</strong> · meaning: <em>Approved</em>
          </p>
          <div className="mt-2 rounded-lg border border-slate-200 px-3 py-2 font-mono text-xs tracking-widest text-slate-500">
            <Typewriter text="••••••••••••" speed={70} delay={3000} />
          </div>
          <svg viewBox="0 0 200 50" className="mt-2 h-12 w-full">
            <motion.path
              d="M5 35 C 25 5, 35 45, 55 25 S 85 10, 95 30 S 130 40, 140 18 S 175 30, 195 20"
              fill="none"
              stroke="#1d35d7"
              strokeWidth="2.2"
              strokeLinecap="round"
              initial={{ pathLength: 0 }}
              animate={{ pathLength: 1 }}
              transition={{ delay: 4, duration: 1.2, ease: 'easeInOut' }}
            />
          </svg>
        </Pop>
        <div className="space-y-2">
          <Pop delay={5.2} from={{ opacity: 0, scale: 0.8 }}>
            <div className="flex items-center gap-2 rounded-xl bg-emerald-600 p-3 text-sm font-semibold text-white shadow-lg shadow-emerald-600/30">
              <ShieldCheck className="h-4 w-4" /> Approved and signed
            </div>
          </Pop>
          <Pop delay={5.7} from={{ opacity: 0, y: 20 }}>
            <div className="rounded-xl border border-slate-200 bg-white p-3 font-mono text-[10px] text-slate-500">
              <p className="font-sans text-[10px] font-bold tracking-wider text-slate-400 uppercase">
                Audit log
              </p>
              <p className="mt-1">
                <span className="text-brand-700">draft.sign</span> · Avery Approver
              </p>
              <p className="flex items-center gap-1">
                <Hash className="h-3 w-3" /> 9f3c…a41e linked to previous entry
              </p>
            </div>
          </Pop>
        </div>
      </div>
    </div>
  );
}
