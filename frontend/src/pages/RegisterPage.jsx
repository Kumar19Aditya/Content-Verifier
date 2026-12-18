import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';
import { motion } from 'motion/react';
import { useMutation } from '@tanstack/react-query';
import { CircleCheck, UserPlus } from 'lucide-react';
import { register } from '../lib/api.js';
import { useMe } from '../lib/auth.js';
import { AuthLayout } from '../components/AuthLayout.jsx';
import { Button } from '../components/ui/Button.jsx';
import { inputClass } from '../components/ui/Field.jsx';
import { PasswordInput } from '../components/ui/PasswordInput.jsx';
import { LEVELS, MIN_LENGTH, passwordScore } from '../lib/password.js';

export function RegisterPage() {
  const me = useMe();
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const send = useMutation({ mutationFn: () => register(name.trim(), email.trim(), password) });
  const score = passwordScore(password);
  const mismatch = confirm.length > 0 && confirm !== password;
  const canSubmit = name.trim().length >= 2 && email && score >= 2 && confirm === password;

  if (me.data) return <Navigate to="/" replace />;

  if (send.isSuccess) {
    return (
      <AuthLayout variant="register">
        <div className="card p-8 text-center" role="status">
          <motion.span
            initial={{ scale: 0.6, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ type: 'spring', stiffness: 260, damping: 18 }}
            className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-emerald-50 text-emerald-600"
          >
            <CircleCheck className="h-8 w-8" aria-hidden="true" />
          </motion.span>
          <h1 className="mt-4 text-xl font-semibold">Request sent</h1>
          <p className="mt-2 text-sm text-slate-600">{send.data.message}</p>
          <Button
            className="mt-6 w-full"
            onClick={() => navigate('/login', { state: { registered: true, email } })}
          >
            Back to sign in
          </Button>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout variant="register">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (canSubmit) send.mutate();
        }}
        className="card p-6 sm:p-8"
        aria-labelledby="register-title"
      >
        <h1 id="register-title" className="text-2xl font-semibold tracking-tight">
          Create an account
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          An administrator approves new accounts and assigns your role.
        </p>
        <div className="mt-6 space-y-4">
          <div>
            <label htmlFor="name" className="block text-sm font-medium text-slate-700">
              Full name
            </label>
            <input
              id="name"
              autoComplete="name"
              required
              minLength={2}
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={inputClass}
            />
          </div>
          <div>
            <label htmlFor="reg-email" className="block text-sm font-medium text-slate-700">
              Work email
            </label>
            <input
              id="reg-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputClass}
            />
          </div>
          <div>
            <PasswordInput
              id="reg-password"
              label="Password"
              value={password}
              onChange={setPassword}
              autoComplete="new-password"
              minLength={MIN_LENGTH}
            />
            <div className="mt-2 flex gap-1" aria-hidden="true">
              {[1, 2, 3, 4].map((i) => (
                <span
                  key={i}
                  className={`h-1.5 flex-1 rounded-full transition-colors duration-300 ${
                    score >= i ? LEVELS[score].color : 'bg-slate-200'
                  }`}
                />
              ))}
            </div>
            <p className="mt-1 text-xs text-slate-500" aria-live="polite">
              {LEVELS[score].label}
            </p>
          </div>
          <div>
            <PasswordInput
              id="reg-confirm"
              label="Confirm password"
              value={confirm}
              onChange={setConfirm}
              autoComplete="new-password"
            />
            {mismatch && <p className="mt-1 text-xs text-red-600">The passwords do not match.</p>}
          </div>
        </div>
        {send.isError && (
          <p
            role="alert"
            className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 ring-1 ring-red-200"
          >
            {send.error.message}
          </p>
        )}
        <Button
          type="submit"
          size="lg"
          icon={UserPlus}
          loading={send.isPending}
          disabled={!canSubmit}
          className="mt-6 w-full"
        >
          Request account
        </Button>
        <div className="mt-6 border-t border-slate-100 pt-5 text-center text-sm text-slate-600">
          Already have an account?{' '}
          <Link to="/login" className="font-semibold text-brand-700 hover:underline">
            Sign in
          </Link>
        </div>
      </form>
    </AuthLayout>
  );
}
