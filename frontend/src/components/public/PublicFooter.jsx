import { Link } from 'react-router';
import { LogoMark } from '../../assets/illustrations.jsx';

export function PublicFooter() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 py-10 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
        <div className="flex items-center gap-3">
          <LogoMark className="h-8 w-8" />
          <div>
            <p className="text-sm font-semibold text-slate-900">HA Question Copilot</p>
            <p className="text-xs text-slate-500">
              Runs on your computer. Public or synthetic documents only.
            </p>
          </div>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-600">
          <Link to="/welcome" className="hover:text-brand-700">
            Home
          </Link>
          <Link to="/docs" className="hover:text-brand-700">
            Docs
          </Link>
          <Link to="/demo" className="hover:text-brand-700">
            Demo
          </Link>
          <Link to="/login" className="hover:text-brand-700">
            Log in
          </Link>
          <Link to="/register" className="hover:text-brand-700">
            Register
          </Link>
        </nav>
      </div>
    </footer>
  );
}
