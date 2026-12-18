import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router';
import { motion } from 'motion/react';
import { Hourglass, Lock } from 'lucide-react';
import { useLogin, useMe } from '../lib/auth.js';
import { AuthLayout } from '../components/AuthLayout.jsx';
import { LoadingState } from '../components/States.jsx';
import { Button } from '../components/ui/Button.jsx';
import { inputClass } from '../components/ui/Field.jsx';
import { PasswordInput } from '../components/ui/PasswordInput.jsx';
import { Stagger, StaggerItem } from '../components/ui/Stagger.jsx';

export function LoginPage() {
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState(location.state?.email ?? '');
  const [password, setPassword] = useState('');
  const from = location.state?.from && location.state.from !== '/login' ? location.state.from : '/';

  if (me.isPending)
    return (
      <div className="mx-auto max-w-lg p-10">
        <LoadingState label="Checking your session…" rows={2} />
      </div>
    );
  if (me.data) return <Navigate to={from} replace />;

  const pending = login.error?.code === 'account_pending';
  return (
    <AuthLayout variant="login">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          login.mutate({ email, password }, { onSuccess: () => navigate(from, { replace: true }) });
        }}
        className="card p-6 shadow-xl shadow-slate-900/5 sm:p-8"
        aria-labelledby="login-title"
      >
        <Stagger>
          <StaggerItem>
            <h1 id="login-title" className="text-2xl font-semibold tracking-tight">
              Sign in
            </h1>
            <p className="mt-1 text-sm text-slate-500">Welcome back. Sign in to continue.</p>
          </StaggerItem>
          {location.state?.registered && (
            <p className="mt-4 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800 ring-1 ring-emerald-200">
              Request sent. You can sign in once an administrator approves your account.
            </p>
          )}
          <StaggerItem className="mt-6">
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-slate-700">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={inputClass}
              />
            </div>
          </StaggerItem>
          <StaggerItem className="mt-4">
            <PasswordInput
              id="password"
              label="Password"
              value={password}
              onChange={setPassword}
              autoComplete="current-password"
            />
          </StaggerItem>
          {login.isError && (
            <motion.p
              role="alert"
              initial={{ opacity: 0, x: -6 }}
              animate={{ opacity: 1, x: pending ? 0 : [0, -6, 6, -3, 3, 0] }}
              transition={{ duration: 0.4 }}
              className={`mt-4 flex items-start gap-2 rounded-lg px-3 py-2 text-sm ring-1 ${
                pending
                  ? 'bg-amber-50 text-amber-900 ring-amber-200'
                  : 'bg-red-50 text-red-700 ring-red-200'
              }`}
            >
              {pending && <Hourglass className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />}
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
          <p className="mt-4 text-center text-xs text-slate-500">
            Forgot your password? Ask an administrator to reset it.
          </p>
          <StaggerItem className="mt-6 border-t border-slate-100 pt-5 text-center text-sm text-slate-600">
            New here?{' '}
            <Link to="/register" className="font-semibold text-brand-700 hover:underline">
              Create an account
            </Link>
          </StaggerItem>
        </Stagger>
      </form>
    </AuthLayout>
  );
}
