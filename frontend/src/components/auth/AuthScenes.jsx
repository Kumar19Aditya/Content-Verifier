import { useEffect, useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { BadgeCheck, CircleCheck, KeyRound, Rocket, Send, UserCheck } from 'lucide-react';

/* Sign-in: citations in an answer light up and trace back to their sources, on a loop. */
const SOURCES = [
  { y: 22, label: 'Stability report', page: 'p. 12', chip: { x: 150, y: 112 } },
  { y: 120, label: 'Module 3.2.P.8', page: '§ 2', chip: { x: 128, y: 152 } },
  { y: 218, label: 'Study EXB-201', page: 'p. 40', chip: { x: 158, y: 192 } },
];
const LINES = [
  [44, 100, 120],
  [44, 112, 100],
  [44, 140, 130],
  [44, 152, 78],
  [44, 180, 104],
  [44, 192, 108],
];

export function SignInScene() {
  const reduce = useReducedMotion();
  const loop = reduce ? {} : { repeat: Infinity, repeatDelay: 2.4 };
  return (
    <svg viewBox="0 0 440 300" className="h-auto w-full max-w-lg" aria-hidden="true">
      <defs>
        <linearGradient id="si-line" x1="0" x2="1">
          <stop offset="0" stopColor="#93b4fd" />
          <stop offset="1" stopColor="#5eead4" />
        </linearGradient>
      </defs>
      {/* answer card */}
      <rect
        x="24"
        y="64"
        width="176"
        height="172"
        rx="16"
        fill="rgba(255,255,255,0.08)"
        stroke="rgba(255,255,255,0.18)"
      />
      <text x="44" y="88" fill="#cbd5e1" fontSize="10" fontWeight="700" letterSpacing="1">
        ANSWER · Q1
      </text>
      {LINES.map(([x, y, w]) => (
        <rect key={y} x={x} y={y - 3} width={w} height="6" rx="3" fill="rgba(255,255,255,0.22)" />
      ))}
      {SOURCES.map((s, i) => {
        const path = `M ${s.chip.x + 14} ${s.chip.y} C 235 ${s.chip.y}, 235 ${s.y + 30}, 272 ${s.y + 30}`;
        const delay = 0.6 + i * 0.7;
        return (
          <g key={s.label}>
            <motion.rect
              x={s.chip.x}
              y={s.chip.y - 8}
              width="16"
              height="16"
              rx="4"
              initial={{ fill: 'rgba(147,180,253,0.25)' }}
              animate={{ fill: ['rgba(147,180,253,0.25)', '#3b66f5', '#3b66f5'] }}
              transition={{ duration: 0.4, delay, ...loop, repeatDelay: loop.repeat ? 2.8 : 0 }}
            />
            <text
              x={s.chip.x + 8}
              y={s.chip.y + 3.5}
              textAnchor="middle"
              fontSize="9"
              fontWeight="700"
              fill="#fff"
            >
              {i + 1}
            </text>
            <motion.path
              d={path}
              fill="none"
              stroke="url(#si-line)"
              strokeWidth="2"
              strokeLinecap="round"
              initial={{ pathLength: 0, opacity: 0.9 }}
              animate={{ pathLength: [0, 1, 1], opacity: [0.9, 0.9, 0] }}
              transition={{ duration: 3, times: [0, 0.3, 1], delay: delay + 0.2, ...loop }}
            />
            {!reduce && (
              <motion.circle
                r="3.5"
                fill="#5eead4"
                style={{ offsetPath: `path('${path}')` }}
                initial={{ offsetDistance: '0%', opacity: 0 }}
                animate={{ offsetDistance: ['0%', '100%'], opacity: [0, 1, 0] }}
                transition={{ duration: 0.9, delay: delay + 0.2, ...loop, repeatDelay: 4.5 }}
              />
            )}
            <motion.g
              initial={{ opacity: 0.45 }}
              animate={{ opacity: [0.45, 1, 1, 0.45] }}
              transition={{ duration: 3, times: [0, 0.15, 0.8, 1], delay: delay + 0.9, ...loop }}
            >
              <rect
                x="272"
                y={s.y}
                width="148"
                height="60"
                rx="14"
                fill="rgba(255,255,255,0.1)"
                stroke="rgba(255,255,255,0.22)"
              />
              <text x="288" y={s.y + 26} fill="#fff" fontSize="12" fontWeight="600">
                {s.label}
              </text>
              <text x="288" y={s.y + 44} fill="#94a3b8" fontSize="10">
                {s.page} · quote found
              </text>
              <circle cx="398" cy={s.y + 30} r="9" fill="#14b8a6" />
              <path
                d={`M393.5 ${s.y + 30} l3 3 l5.5 -6`}
                stroke="#fff"
                strokeWidth="2"
                fill="none"
                strokeLinecap="round"
              />
            </motion.g>
          </g>
        );
      })}
    </svg>
  );
}

/* Sign-up: the path from request to first answer, step by step, on a loop. */
const JOURNEY = [
  { icon: Send, title: 'Request an account', text: 'Name, work email, and a strong password.' },
  {
    icon: UserCheck,
    title: 'An admin approves it',
    text: 'Until then, sign-in tells you it is waiting.',
  },
  { icon: KeyRound, title: 'You get a role', text: null },
  { icon: Rocket, title: 'Start answering', text: 'Sign in and open your first question.' },
];
const ROLES = ['Coordinator', 'Expert', 'Approver', 'Admin'];

export function SignUpScene() {
  const reduce = useReducedMotion();
  const [step, setStep] = useState(reduce ? JOURNEY.length : 0);
  const [role, setRole] = useState(1);
  useEffect(() => {
    if (reduce) return undefined;
    const t = setInterval(() => setStep((s) => (s >= JOURNEY.length + 1 ? 0 : s + 1)), 1500);
    return () => clearInterval(t);
  }, [reduce]);
  useEffect(() => {
    if (reduce) return undefined;
    const t = setInterval(() => setRole((r) => (r + 1) % ROLES.length), 900);
    return () => clearInterval(t);
  }, [reduce]);

  return (
    <ol className="relative w-full max-w-md space-y-3 text-left" aria-label="How joining works">
      <span aria-hidden="true" className="absolute top-6 bottom-6 left-[1.4rem] w-px bg-white/15" />
      <motion.span
        aria-hidden="true"
        className="absolute top-6 left-[1.4rem] w-px origin-top bg-gradient-to-b from-teal-300 to-emerald-400"
        animate={{ height: `${(Math.min(step, JOURNEY.length - 1) / (JOURNEY.length - 1)) * 82}%` }}
        transition={{ duration: 0.6, ease: 'easeInOut' }}
      />
      {JOURNEY.map((j, i) => {
        const done = step > i;
        const current = step === i;
        return (
          <motion.li
            key={j.title}
            animate={{ opacity: done || current ? 1 : 0.5, x: current ? 6 : 0 }}
            transition={{ duration: 0.4 }}
            className={`relative flex gap-4 rounded-2xl p-3 transition-colors duration-500 ${
              current ? 'bg-white/10 ring-1 ring-white/15' : ''
            }`}
          >
            <span className="relative grid h-11 w-11 shrink-0 place-items-center">
              {current && !reduce && (
                <motion.span
                  className="absolute inset-0 rounded-full bg-teal-300/40"
                  animate={{ scale: [1, 1.5], opacity: [0.6, 0] }}
                  transition={{ duration: 1.1, repeat: Infinity }}
                />
              )}
              <span
                className={`relative grid h-11 w-11 place-items-center rounded-full transition-colors duration-500 ${
                  done
                    ? 'bg-emerald-400 text-emerald-950'
                    : current
                      ? 'bg-teal-300 text-teal-950'
                      : 'bg-white/10 text-white/70'
                }`}
              >
                {done ? <CircleCheck className="h-5 w-5" /> : <j.icon className="h-5 w-5" />}
              </span>
            </span>
            <div className="min-w-0 pt-1">
              <p className="font-semibold text-white">{j.title}</p>
              {j.text ? (
                <p className="text-sm text-slate-300">{j.text}</p>
              ) : (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {ROLES.map((r, k) => (
                    <span
                      key={r}
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold transition-all duration-300 ${
                        k === role
                          ? 'scale-105 bg-teal-300 text-teal-950'
                          : 'bg-white/10 text-slate-300'
                      }`}
                    >
                      {r}
                    </span>
                  ))}
                </div>
              )}
            </div>
            {done && (
              <motion.span
                initial={{ scale: 0 }}
                animate={{ scale: 1 }}
                className="ml-auto self-center text-emerald-300"
                aria-hidden="true"
              >
                <BadgeCheck className="h-5 w-5" />
              </motion.span>
            )}
          </motion.li>
        );
      })}
    </ol>
  );
}
