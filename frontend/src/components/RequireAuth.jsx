import { Navigate, Outlet, useLocation } from 'react-router';
import { signedOutInThisTab, useMe } from '../lib/auth.js';
import { ErrorState, LoadingState } from './States.jsx';

/**
 * Shows its child routes only to a signed-in user. A visitor who opens the home address
 * sees the welcome page; one who opens any other page is asked to sign in first.
 */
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
    if (location.pathname === '/' && !signedOutInThisTab())
      return <Navigate to="/welcome" replace />;
    const from = location.pathname + location.search;
    return <Navigate to="/login" replace state={{ from }} />;
  }
  return <Outlet />;
}
