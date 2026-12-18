import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Hourglass, UserPlus, Users, X } from 'lucide-react';
import { createUserAccount, fetchUsers, updateUser } from '../lib/api.js';
import { hasPermission, useMe } from '../lib/auth.js';
import { formatUtc } from '../lib/format.js';
import { ROLE_LABELS } from '../lib/nav.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';
import { Field, inputClass } from '../components/ui/Field.jsx';
import { useToast } from '../components/ui/toastContext.js';

const ROLES = ['coordinator', 'expert', 'approver', 'admin'];

function useUserUpdate() {
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: ({ id, changes }) => updateUser(id, changes),
    onSuccess: (data) => {
      toast.show(`${data.user.name} updated.`);
      queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (err) => toast.show(err.message, 'error'),
  });
}

function PendingRequest({ user }) {
  const [role, setRole] = useState('expert');
  const update = useUserUpdate();
  return (
    <motion.li
      layout
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, x: 20 }}
      className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-200 bg-amber-50/50 p-4"
    >
      <span className="grid h-10 w-10 place-items-center rounded-full bg-amber-100 text-amber-700">
        <Hourglass className="h-4 w-4" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="font-medium text-slate-900">{user.name}</p>
        <p className="truncate text-sm text-slate-500">
          {user.email} · requested {formatUtc(user.requested_at)}
        </p>
      </div>
      <select
        value={role}
        onChange={(e) => setRole(e.target.value)}
        aria-label={`Role for ${user.name}`}
        className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm"
      >
        {ROLES.map((r) => (
          <option key={r} value={r}>
            {ROLE_LABELS[r]}
          </option>
        ))}
      </select>
      <Button
        size="sm"
        icon={Check}
        loading={update.isPending}
        onClick={() =>
          update.mutate({
            id: user.id,
            changes: { active: true, role, reason: `Access request approved as ${role}` },
          })
        }
      >
        Approve
      </Button>
      <Button
        size="sm"
        variant="secondary"
        icon={X}
        onClick={() =>
          update.mutate({
            id: user.id,
            changes: { pending: false, reason: 'Access request rejected' },
          })
        }
      >
        Reject
      </Button>
    </motion.li>
  );
}

function UserRow({ user, isMe }) {
  const update = useUserUpdate();
  const [reason, setReason] = useState('');
  const [draft, setDraft] = useState(null);
  const status = user.pending ? 'pending' : user.active ? 'active' : 'disabled';
  return (
    <tr className="align-middle hover:bg-slate-50/70">
      <td className="px-4 py-3">
        <p className="font-medium text-slate-900">
          {user.name} {isMe && <span className="text-xs text-slate-400">(you)</span>}
        </p>
        <p className="text-xs text-slate-500">{user.email}</p>
      </td>
      <td className="px-4 py-3">
        <select
          value={draft?.role ?? user.role}
          disabled={isMe || user.pending}
          onChange={(e) => setDraft({ role: e.target.value })}
          aria-label={`Role of ${user.name}`}
          className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm disabled:bg-slate-50"
        >
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {ROLE_LABELS[r]}
            </option>
          ))}
        </select>
      </td>
      <td className="px-4 py-3">
        <Badge tone={status === 'active' ? 'green' : status === 'pending' ? 'amber' : 'slate'} dot>
          {status}
        </Badge>
      </td>
      <td className="px-4 py-3 text-xs whitespace-nowrap text-slate-500">
        {formatUtc(user.created_at)}
      </td>
      <td className="px-4 py-3">
        {draft ? (
          <form
            className="flex items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              update.mutate(
                { id: user.id, changes: { ...draft, reason } },
                { onSuccess: () => setDraft(null) },
              );
            }}
          >
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Reason"
              aria-label={`Reason for changing ${user.name}`}
              required
              minLength={3}
              className="w-36 rounded-lg border border-slate-300 px-2 py-1 text-sm"
            />
            <Button size="sm" type="submit" loading={update.isPending}>
              Save
            </Button>
            <Button size="sm" variant="ghost" type="button" onClick={() => setDraft(null)}>
              Cancel
            </Button>
          </form>
        ) : (
          !isMe &&
          !user.pending && (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setDraft({ active: !user.active })}
            >
              {user.active ? 'Disable' : 'Enable'}
            </Button>
          )
        )}
      </td>
    </tr>
  );
}

function CreateUser({ onDone }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState({ name: '', email: '', role: 'expert', password: '' });
  const create = useMutation({
    mutationFn: () => createUserAccount(form),
    onSuccess: (data) => {
      toast.show(`Account created for ${data.user.name}. Share the password securely.`);
      queryClient.invalidateQueries({ queryKey: ['users'] });
      onDone();
    },
  });
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  return (
    <motion.form
      initial={{ opacity: 0, height: 0 }}
      animate={{ opacity: 1, height: 'auto' }}
      exit={{ opacity: 0, height: 0 }}
      onSubmit={(e) => {
        e.preventDefault();
        create.mutate();
      }}
      className="grid gap-4 overflow-hidden border-b border-slate-100 p-5 md:grid-cols-4"
    >
      <Field label="Full name">
        <input value={form.name} onChange={set('name')} required className={inputClass} />
      </Field>
      <Field label="Email">
        <input
          type="email"
          value={form.email}
          onChange={set('email')}
          required
          className={inputClass}
        />
      </Field>
      <Field label="Role">
        <select value={form.role} onChange={set('role')} className={inputClass}>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {ROLE_LABELS[r]}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Temporary password" hint="(12+ characters)">
        <input
          type="text"
          value={form.password}
          onChange={set('password')}
          minLength={12}
          required
          className={inputClass}
        />
      </Field>
      <div className="flex items-center gap-3 md:col-span-4">
        <Button type="submit" icon={UserPlus} loading={create.isPending}>
          Create account
        </Button>
        {create.isError && <p className="text-sm text-red-700">{create.error.message}</p>}
      </div>
    </motion.form>
  );
}

export function UsersPage() {
  const { data: me } = useMe();
  const [creating, setCreating] = useState(false);
  const allowed = hasPermission(me, 'users.manage');
  const users = useQuery({
    queryKey: ['users'],
    queryFn: ({ signal }) => fetchUsers({ signal }),
    enabled: allowed,
  });
  if (!allowed)
    return (
      <ErrorState
        title="Not available for your role"
        error={{ message: 'Only admins manage users.' }}
      />
    );
  if (users.isPending) return <LoadingState label="Loading users…" />;
  if (users.isError) return <ErrorState error={users.error} onRetry={() => users.refetch()} />;
  const list = users.data.users;
  const pending = list.filter((u) => u.pending);
  const others = list.filter((u) => !u.pending);
  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Users"
        description="Approve access requests, change roles, and turn accounts on or off. Every change is audited with its reason."
      />
      <Card aria-label="Access requests" className="mb-6">
        <CardHeader
          title="Access requests"
          icon={Hourglass}
          description="People who signed up and are waiting for approval."
          actions={pending.length > 0 && <Badge tone="amber">{pending.length} waiting</Badge>}
        />
        {pending.length === 0 ? (
          <p className="p-5 text-sm text-slate-500">No requests waiting.</p>
        ) : (
          <ul className="space-y-3 p-5">
            <AnimatePresence initial={false}>
              {pending.map((u) => (
                <PendingRequest key={u.id} user={u} />
              ))}
            </AnimatePresence>
          </ul>
        )}
      </Card>
      <Card aria-label="All users">
        <CardHeader
          title="All users"
          icon={Users}
          actions={
            <Button
              size="sm"
              variant={creating ? 'ghost' : 'primary'}
              icon={creating ? X : UserPlus}
              onClick={() => setCreating((c) => !c)}
            >
              {creating ? 'Close' : 'New user'}
            </Button>
          }
        />
        <AnimatePresence>
          {creating && <CreateUser onDone={() => setCreating(false)} />}
        </AnimatePresence>
        {others.length === 0 ? (
          <div className="p-5">
            <EmptyState kind="audit" title="No users" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-sm">
              <thead className="bg-slate-50/80 text-left text-xs font-semibold text-slate-500">
                <tr>
                  <th className="px-4 py-3">User</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3">Change</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {others.map((u) => (
                  <UserRow key={u.id} user={u} isMe={u.id === me?.id} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
