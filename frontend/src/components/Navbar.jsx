import { Link, useLocation } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';

export default function Navbar({ isDemoMode = true }) {
  const location = useLocation();
  const { currentLanguage } = useLanguage();

  const navItems = [
    { path: '/', label: 'Home' },
    { path: '/elder', label: currentLanguage.elderTab },
    { path: '/family', label: currentLanguage.familyTab },
  ];

  return (
    <header className="border-b-2 border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center justify-between gap-4">
          <Link
            to="/"
            className="flex items-center gap-3 text-slate-900 no-underline"
          >
            <img
              src="/shield.svg"
              alt="ElderShield Voice logo"
              className="h-11 w-11 shrink-0"
            />
            <div>
              <span className="block text-2xl font-extrabold tracking-tight text-slate-900">
                ElderShield{' '}
                <span className="bg-gradient-to-r from-blue-600 to-purple-600 bg-clip-text text-transparent">
                  Voice
                </span>
              </span>
              <span className="block text-sm font-medium text-slate-600">
                Multilingual Elderly Safety Platform
              </span>
            </div>
          </Link>

          {isDemoMode && (
            <span
              className="inline-flex items-center gap-2 rounded-full border-2 border-purple-300 bg-purple-50 px-3.5 py-1.5 text-sm font-bold text-purple-900"
              aria-label="Demo Mode active"
            >
              <span className="h-2.5 w-2.5 rounded-full bg-purple-600" />
              Demo Mode
            </span>
          )}
        </div>

        <nav aria-label="Primary navigation" className="flex flex-wrap gap-2">
          {navItems.map((item) => {
            const isActive = location.pathname === item.path;
            return (
              <Link
                key={item.path}
                to={item.path}
                className={`inline-flex min-h-[48px] items-center rounded-xl px-5 py-2.5 text-base font-bold transition-colors ${
                  isActive
                    ? 'bg-blue-600 text-white shadow-sm'
                    : 'border-2 border-slate-200 bg-slate-50 text-slate-900 hover:border-blue-500 hover:bg-blue-50'
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
