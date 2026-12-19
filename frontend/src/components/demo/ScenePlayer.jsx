import { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw } from 'lucide-react';
import { DemoWindow } from './DemoScenes.jsx';
import { SCENES, SCENE_MS } from './scenes.js';

/**
 * Plays the demo scenes one after another. The full version lists the steps beside the
 * screen; the compact one (for the home page) shows only the screen and dots.
 */
export function ScenePlayer({ compact = false }) {
  const reduce = useReducedMotion();
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(!reduce);
  const [round, setRound] = useState(0);
  const scene = SCENES[index];
  const Scene = scene.Component;

  useEffect(() => {
    if (!playing) return undefined;
    const timer = setTimeout(() => setIndex((i) => (i + 1) % SCENES.length), SCENE_MS);
    return () => clearTimeout(timer);
  }, [playing, index, round]);

  const go = (i) => {
    setIndex((i + SCENES.length) % SCENES.length);
    setRound((r) => r + 1);
  };

  const screen = (
    <div className="relative">
      <AnimatePresence mode="wait">
        <motion.div
          key={`${scene.id}-${round}`}
          initial={{ opacity: 0, y: 16, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -12, scale: 0.98 }}
          transition={{ duration: 0.35 }}
        >
          <DemoWindow title={scene.path} bodyClass={compact ? 'h-[330px]' : undefined}>
            <Scene />
          </DemoWindow>
        </motion.div>
      </AnimatePresence>
    </div>
  );

  if (compact) {
    return (
      <div>
        {screen}
        <div className="mt-5 flex items-center justify-center gap-2">
          {SCENES.map((s, i) => (
            <button
              key={s.id}
              type="button"
              onClick={() => go(i)}
              aria-label={`Show step ${i + 1}: ${s.title}`}
              className="relative h-1.5 w-8 overflow-hidden rounded-full bg-white/20"
            >
              {i === index && (
                <motion.span
                  key={`${index}-${round}`}
                  className="absolute inset-y-0 left-0 bg-teal-300"
                  initial={{ width: '0%' }}
                  animate={{ width: '100%' }}
                  transition={{ duration: playing ? SCENE_MS / 1000 : 0, ease: 'linear' }}
                />
              )}
              {i < index && <span className="absolute inset-0 bg-white/50" />}
            </button>
          ))}
        </div>
        <p className="mt-3 text-center text-sm font-medium text-slate-300" aria-live="polite">
          {index + 1}. {scene.title}
        </p>
      </div>
    );
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.4fr)] lg:items-start">
      <ol className="space-y-2" aria-label="Demo steps">
        {SCENES.map((s, i) => {
          const active = i === index;
          return (
            <li key={s.id}>
              <button
                type="button"
                onClick={() => go(i)}
                aria-current={active ? 'step' : undefined}
                className={`relative w-full overflow-hidden rounded-2xl p-4 text-left transition ${
                  active
                    ? 'bg-white shadow-lg ring-1 shadow-brand-900/5 ring-brand-200'
                    : 'hover:bg-white/70'
                }`}
              >
                <div className="flex items-center gap-3">
                  <span
                    className={`grid h-8 w-8 shrink-0 place-items-center rounded-full text-sm font-bold transition ${
                      active
                        ? 'bg-brand-600 text-white'
                        : i < index
                          ? 'bg-brand-100 text-brand-700'
                          : 'bg-slate-200 text-slate-500'
                    }`}
                  >
                    {i + 1}
                  </span>
                  <span className={`font-semibold ${active ? 'text-slate-900' : 'text-slate-600'}`}>
                    {s.title}
                  </span>
                </div>
                <AnimatePresence initial={false}>
                  {active && (
                    <motion.p
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      className="overflow-hidden pl-11 text-sm leading-relaxed text-slate-600"
                    >
                      <span className="block pt-2">{s.caption}</span>
                    </motion.p>
                  )}
                </AnimatePresence>
                {active && playing && (
                  <motion.span
                    key={`${index}-${round}`}
                    className="absolute bottom-0 left-0 h-0.5 bg-gradient-to-r from-brand-500 to-teal-400"
                    initial={{ width: '0%' }}
                    animate={{ width: '100%' }}
                    transition={{ duration: SCENE_MS / 1000, ease: 'linear' }}
                  />
                )}
              </button>
            </li>
          );
        })}
      </ol>
      <div>
        {screen}
        <div className="mt-5 flex items-center justify-center gap-2">
          <button
            type="button"
            onClick={() => go(index - 1)}
            className="rounded-full p-2.5 text-slate-600 ring-1 ring-slate-200 transition hover:bg-white"
            aria-label="Previous step"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            className="inline-flex items-center gap-2 rounded-full bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-lg transition hover:bg-slate-800"
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {playing ? 'Pause' : 'Play'}
          </button>
          <button
            type="button"
            onClick={() => go(index)}
            className="rounded-full p-2.5 text-slate-600 ring-1 ring-slate-200 transition hover:bg-white"
            aria-label="Replay this step"
          >
            <RotateCcw className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => go(index + 1)}
            className="rounded-full p-2.5 text-slate-600 ring-1 ring-slate-200 transition hover:bg-white"
            aria-label="Next step"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
        <p className="sr-only" aria-live="polite">
          Step {index + 1} of {SCENES.length}: {scene.title}. {scene.caption}
        </p>
      </div>
    </div>
  );
}
