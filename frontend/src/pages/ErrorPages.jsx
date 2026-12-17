import { Link, isRouteErrorResponse, useRouteError } from 'react-router';
import { ErrorState } from '../components/States.jsx';

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-lg py-16 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <p className="mt-2 text-sm text-slate-600">This address does not match any page.</p>
      <Link to="/" className="mt-4 inline-block text-sm font-medium text-blue-700 hover:underline">
        Go to the dashboard
      </Link>
    </div>
  );
}

export function RouteErrorPage() {
  const error = useRouteError();
  const message = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : (error?.message ?? 'Unknown error');
  return (
    <div className="mx-auto max-w-lg p-10">
      <ErrorState title="This page failed to load" error={{ message }} />
    </div>
  );
}
