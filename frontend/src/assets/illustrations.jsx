/* Original inline SVG illustrations for the app (no external images). Decorative ones are
   aria-hidden; the logo has an accessible name. */
import { useId } from 'react';
import { motion, useReducedMotion } from 'motion/react';

export function LogoMark({ className = 'h-9 w-9' }) {
  // A unique gradient id per copy: duplicate ids break the logo when one copy is hidden.
  const gid = `lm-${useId().replace(/:/g, '')}`;
  return (
    <svg viewBox="0 0 40 40" className={className} role="img" aria-label="HA Question Copilot">
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#608cfa" />
          <stop offset="1" stopColor="#2dd4bf" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill={`url(#${gid})`} />
      <path
        d="M12 11h11l5 5v13a2 2 0 0 1-2 2H12a2 2 0 0 1-2-2V13a2 2 0 0 1 2-2Z"
        fill="#fff"
        opacity=".95"
      />
      <path d="M23 11v5h5" fill="#dbe6fe" />
      <path d="M14 20h9M14 24h6" stroke="#3b66f5" strokeWidth="2" strokeLinecap="round" />
      <circle cx="27" cy="27" r="6" fill="#0b1220" />
      <path
        d="m24.6 27 1.7 1.7 3.2-3.4"
        stroke="#2dd4bf"
        strokeWidth="1.8"
        fill="none"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/* Login hero: a letter splitting into questions, linked to cited evidence. */
export function HeroIllustration({ className = 'w-full max-w-md' }) {
  const reduce = useReducedMotion();
  const draw = (delay) =>
    reduce
      ? {}
      : {
          initial: { pathLength: 0, opacity: 0 },
          animate: { pathLength: 1, opacity: 1 },
          transition: { duration: 1.2, delay, ease: 'easeInOut' },
        };
  const pop = (delay) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 12, scale: 0.96 },
          animate: { opacity: 1, y: 0, scale: 1 },
          transition: { duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] },
        };
  return (
    <svg viewBox="0 0 420 320" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="hero-card" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity=".16" />
          <stop offset="1" stopColor="#ffffff" stopOpacity=".06" />
        </linearGradient>
        <linearGradient id="hero-line" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#93b4fd" />
          <stop offset="1" stopColor="#2dd4bf" />
        </linearGradient>
      </defs>
      {/* Letter */}
      <motion.g {...pop(0.1)}>
        <rect
          x="20"
          y="70"
          width="120"
          height="160"
          rx="14"
          fill="url(#hero-card)"
          stroke="#ffffff"
          strokeOpacity=".25"
        />
        <rect x="36" y="88" width="56" height="8" rx="4" fill="#ffffff" opacity=".7" />
        {[110, 126, 142, 158, 174, 190, 206].map((y, i) => (
          <rect
            key={y}
            x="36"
            y={y}
            width={i % 3 === 2 ? 60 : 88}
            height="5"
            rx="2.5"
            fill="#ffffff"
            opacity=".35"
          />
        ))}
        <rect x="96" y="84" width="32" height="14" rx="7" fill="#f59e0b" opacity=".9" />
      </motion.g>
      {/* Connectors */}
      {[96, 160, 224].map((y, i) => (
        <motion.path
          key={y}
          d={`M140 150 C 175 150, 175 ${y}, 205 ${y}`}
          stroke="url(#hero-line)"
          strokeWidth="2"
          fill="none"
          strokeDasharray="4 5"
          {...draw(0.5 + i * 0.15)}
        />
      ))}
      {/* Questions */}
      {[
        { y: 76, label: 'Q1', w: 120, tone: '#93b4fd' },
        { y: 140, label: 'Q2', w: 104, tone: '#2dd4bf' },
        { y: 204, label: 'Q3', w: 128, tone: '#c4b5fd' },
      ].map((q, i) => (
        <motion.g key={q.label} {...pop(0.9 + i * 0.15)}>
          <rect
            x="205"
            y={q.y}
            width="180"
            height="40"
            rx="12"
            fill="url(#hero-card)"
            stroke="#ffffff"
            strokeOpacity=".22"
          />
          <rect x="217" y={q.y + 11} width="26" height="18" rx="6" fill={q.tone} opacity=".9" />
          <text
            x="230"
            y={q.y + 24}
            textAnchor="middle"
            fontSize="10"
            fontWeight="700"
            fill="#0b1220"
          >
            {q.label}
          </text>
          <rect x="252" y={q.y + 13} width={q.w} height="5" rx="2.5" fill="#ffffff" opacity=".55" />
          <rect
            x="252"
            y={q.y + 23}
            width={q.w - 40}
            height="5"
            rx="2.5"
            fill="#ffffff"
            opacity=".3"
          />
        </motion.g>
      ))}
      {/* Citation badge */}
      <motion.g {...pop(1.6)} className="animate-float">
        <rect x="290" y="256" width="110" height="36" rx="18" fill="#0b1220" opacity=".55" />
        <circle cx="310" cy="274" r="9" fill="#2dd4bf" />
        <path
          d="m305.5 274 3 3 5.5-6"
          stroke="#0b1220"
          strokeWidth="2"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <text x="326" y="278" fontSize="11" fontWeight="600" fill="#e2e8f0">
          Cited · p. 3
        </text>
      </motion.g>
      {/* Magnifier */}
      <motion.g {...pop(1.3)}>
        <circle cx="96" cy="262" r="20" fill="none" stroke="#2dd4bf" strokeWidth="4" />
        <path d="m110 276 14 14" stroke="#2dd4bf" strokeWidth="5" strokeLinecap="round" />
      </motion.g>
    </svg>
  );
}

const EMPTY_ART = {
  documents: (
    <>
      <rect x="44" y="26" width="64" height="82" rx="10" fill="#eef4ff" stroke="#bfd3fe" />
      <rect x="30" y="38" width="64" height="82" rx="10" fill="#fff" stroke="#93b4fd" />
      {[56, 68, 80, 92].map((y) => (
        <rect key={y} x="42" y={y} width={y === 92 ? 26 : 40} height="5" rx="2.5" fill="#bfd3fe" />
      ))}
      <circle cx="104" cy="104" r="16" fill="#3b66f5" />
      <path d="M104 96v16M96 104h16" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
    </>
  ),
  letters: (
    <>
      <rect x="26" y="40" width="92" height="64" rx="10" fill="#fff" stroke="#93b4fd" />
      <path d="m28 44 44 32 44-32" fill="none" stroke="#93b4fd" strokeWidth="2" />
      <circle cx="108" cy="42" r="12" fill="#f59e0b" />
      <text x="108" y="47" textAnchor="middle" fontSize="13" fontWeight="700" fill="#fff">
        ?
      </text>
    </>
  ),
  questions: (
    <>
      <rect x="24" y="30" width="96" height="26" rx="9" fill="#fff" stroke="#93b4fd" />
      <rect x="24" y="62" width="96" height="26" rx="9" fill="#fff" stroke="#bfd3fe" />
      <rect x="24" y="94" width="96" height="26" rx="9" fill="#fff" stroke="#dbe6fe" />
      {[43, 75, 107].map((y) => (
        <g key={y}>
          <circle cx="38" cy={y} r="5" fill="#2dd4bf" />
          <rect x="50" y={y - 3} width="56" height="6" rx="3" fill="#dbe6fe" />
        </g>
      ))}
    </>
  ),
  audit: (
    <>
      <path
        d="M72 22 112 36v30c0 26-18 42-40 50-22-8-40-24-40-50V36Z"
        fill="#eef4ff"
        stroke="#93b4fd"
        strokeWidth="2"
      />
      <path
        d="m56 70 11 11 22-23"
        fill="none"
        stroke="#3b66f5"
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </>
  ),
  chart: (
    <>
      <rect x="26" y="26" width="92" height="92" rx="12" fill="#fff" stroke="#bfd3fe" />
      {[
        [40, 80, 14],
        [60, 60, 34],
        [80, 70, 24],
        [100, 46, 48],
      ].map(([x, y, h]) => (
        <rect key={x} x={x - 6} y={y} width="12" height={h + 14} rx="3" fill="#93b4fd" />
      ))}
    </>
  ),
  search: (
    <>
      <circle cx="64" cy="64" r="30" fill="#eef4ff" stroke="#93b4fd" strokeWidth="4" />
      <path d="m86 86 22 22" stroke="#3b66f5" strokeWidth="8" strokeLinecap="round" />
    </>
  ),
};

export function EmptyIllustration({ kind = 'documents', className = 'h-28 w-28' }) {
  return (
    <svg viewBox="0 0 144 144" className={className} aria-hidden="true">
      <circle cx="72" cy="72" r="66" fill="#f8fafc" />
      {EMPTY_ART[kind] ?? EMPTY_ART.documents}
    </svg>
  );
}

export function ErrorIllustration({ className = 'h-20 w-20' }) {
  return (
    <svg viewBox="0 0 96 96" className={className} aria-hidden="true">
      <circle cx="48" cy="48" r="44" fill="#fef2f2" />
      <path
        d="M48 22 76 70H20Z"
        fill="#fff"
        stroke="#f87171"
        strokeWidth="3"
        strokeLinejoin="round"
      />
      <path d="M48 40v14" stroke="#dc2626" strokeWidth="4" strokeLinecap="round" />
      <circle cx="48" cy="62" r="2.8" fill="#dc2626" />
    </svg>
  );
}

export function NotFoundIllustration({ className = 'h-40 w-40' }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <circle cx="80" cy="80" r="72" fill="#eef4ff" />
      <text x="80" y="92" textAnchor="middle" fontSize="44" fontWeight="800" fill="#93b4fd">
        404
      </text>
      <circle cx="112" cy="112" r="14" fill="none" stroke="#3b66f5" strokeWidth="5" />
      <path d="m122 122 12 12" stroke="#3b66f5" strokeWidth="6" strokeLinecap="round" />
    </svg>
  );
}
