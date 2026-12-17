import { Navigate, Outlet, useLocation } from 'react-router';
import { useMe } from '../lib/auth.js';
import { ErrorState, LoadingState } from './States.jsx';

/** Shows its child routes only to a signed-in user; otherwise sends them to /login. */
export function RequireAuth() {
  const location = useLocation();
  const me = useMe();
  if (me.isPending) return <LoadingState label="Checking your session…" />;
  if (me.isError) {
    return (
      <div className="mx-auto max-w-lg p-10">
        <ErrorState
          title="Could not check your session"
          error={me.error}
          onRetry={() => me.refetch()}
        />
      </div>
    );
  }
  if (!me.data) {
    const from = location.pathname + location.search;
    return <Navigate to="/login" replace state={{ from }} />;
  }
  return <Outlet />;
}
