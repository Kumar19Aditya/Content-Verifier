import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router';
import { motion } from 'motion/react';
import { BookOpen, Lock, Quote, ShieldCheck } from 'lucide-react';
import { HeroIllustration, LogoMark } from '../assets/illustrations.jsx';
import { useLogin, useMe } from '../lib/auth.js';
import { LoadingState } from '../components/States.jsx';
import { Button } from '../components/ui/Button.jsx';

const POINTS = [
  { icon: BookOpen, text: 'Splits regulator letters into questions and finds the evidence' },
  { icon: Quote, text: 'Every claim cites an exact passage, checked by code' },
  { icon: ShieldCheck, text: 'People edit, approve and sign. Nothing is sent to a regulator' },
];

export function LoginPage() {
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const from = location.state?.from && location.state.from !== '/login' ? location.state.from : '/';

  if (me.isPending)
    return (
      <div className="mx-auto max-w-lg p-10">
        <LoadingState label="Checking your session…" rows={2} />
      </div>
    );
  if (me.data) return <Navigate to={from} replace />;

  function onSubmit(event) {
    event.preventDefault();
    login.mutate({ email, password }, { onSuccess: () => navigate(from, { replace: true }) });
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden bg-gradient-to-br from-ink via-[#13245c] to-brand-800 p-12 text-white lg:flex lg:flex-col">
        <div className="pointer-events-none absolute -top-32 -left-24 h-96 w-96 rounded-full bg-brand-500/30 blur-3xl" />
        <div className="pointer-events-none absolute -right-24 bottom-0 h-96 w-96 animate-float rounded-full bg-teal-400/20 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <LogoMark className="h-10 w-10" />
          <span className="text-lg font-semibold">HA Question Copilot</span>
        </div>
        <div className="relative mt-auto mb-auto">
          <motion.h2
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="max-w-md text-3xl leading-tight font-semibold"
          >
            Answer health authority questions with{' '}
            <span className="bg-gradient-to-r from-brand-200 to-teal-300 bg-clip-text text-transparent">
              evidence you can trace
            </span>
          </motion.h2>
          <HeroIllustration className="mt-8 w-full max-w-lg" />
          <ul className="mt-8 space-y-3">
            {POINTS.map(({ icon: Icon, text }, i) => (
              <motion.li
                key={text}
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 0.4 + i * 0.12 }}
                className="flex items-center gap-3 text-sm text-slate-200"
              >
                <span className="grid h-8 w-8 place-items-center rounded-lg bg-white/10">
                  <Icon className="h-4 w-4 text-teal-300" aria-hidden="true" />
                </span>
                {text}
              </motion.li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-slate-400">
          Runs locally. Synthetic and public data only.
        </p>
      </section>

      <section className="flex items-center justify-center bg-slate-50 p-6">
        <motion.form
          onSubmit={onSubmit}
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
          className="card w-full max-w-sm p-8"
          aria-labelledby="login-title"
        >
          <div className="mb-6 flex items-center gap-3 lg:hidden">
            <LogoMark className="h-9 w-9" />
            <span className="font-semibold">HA Question Copilot</span>
          </div>
          <h1 id="login-title" className="text-2xl font-semibold tracking-tight">
            Sign in
          </h1>
          <p className="mt-1 text-sm text-slate-500">HA Question Copilot</p>

          <label htmlFor="email" className="mt-7 block text-sm font-medium text-slate-700">
            Email
          </label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm shadow-sm transition focus:border-brand-500 focus:ring-4 focus:ring-brand-100 focus:outline-none"
          />

          <label htmlFor="password" className="mt-4 block text-sm font-medium text-slate-700">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm shadow-sm transition focus:border-brand-500 focus:ring-4 focus:ring-brand-100 focus:outline-none"
          />

          {login.isError && (
            <motion.p
              role="alert"
              initial={{ opacity: 0, x: -6 }}
              animate={{ opacity: 1, x: [0, -6, 6, -3, 3, 0] }}
              transition={{ duration: 0.4 }}
              className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 ring-1 ring-red-200"
            >
              {login.error.message}
            </motion.p>
          )}

          <Button
            type="submit"
            size="lg"
            loading={login.isPending}
            icon={Lock}
            className="mt-6 w-full"
          >
            {login.isPending ? 'Signing in…' : 'Sign in'}
          </Button>
          <p className="mt-5 text-xs leading-relaxed text-slate-500">
            Demo accounts are created with <code>python -m app.cli seed-demo-users</code>.
          </p>
        </motion.form>
      </section>
    </div>
  );
}
