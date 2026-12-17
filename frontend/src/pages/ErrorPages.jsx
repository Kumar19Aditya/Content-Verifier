import { Link, isRouteErrorResponse, useRouteError } from 'react-router';
import { NotFoundIllustration } from '../assets/illustrations.jsx';
import { ErrorState } from '../components/States.jsx';

export function NotFoundPage() {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center py-16 text-center">
      <NotFoundIllustration />
      <h1 className="mt-4 text-xl font-semibold">Page not found</h1>
      <p className="mt-2 text-sm text-slate-500">This address does not match any page.</p>
      <Link to="/" className="mt-5 text-sm font-medium text-brand-700 hover:underline">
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
