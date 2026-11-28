import { Link } from 'react-router-dom';
import LanguageSelector from '../components/LanguageSelector';
import StatusBanner from '../components/StatusBanner';
import { useLanguage } from '../context/LanguageContext';

export default function HomePage({ systemStatus }) {
  const { currentLanguage } = useLanguage();

  return (
    <div className="space-y-8">
      <StatusBanner status={systemStatus} />

      <section
        aria-labelledby="welcome-heading"
        className="rounded-3xl border-2 border-slate-200 bg-white p-6 shadow-sm sm:p-10"
      >
        <div className="max-w-3xl space-y-5">
          <span className="inline-block rounded-full bg-blue-100 px-4 py-1.5 text-sm font-bold text-blue-900">
            Voice-First Safety Foundation
          </span>
          <h1
            id="welcome-heading"
            className="text-3xl font-extrabold tracking-tight text-slate-900 sm:text-5xl"
          >
            {currentLanguage.welcomeTitle}
          </h1>
          <p className="text-lg leading-relaxed text-slate-700 sm:text-xl">
            {currentLanguage.welcomeSubtitle}
          </p>
        </div>

        <div className="mt-8 space-y-3">
          <h2 className="text-lg font-bold text-slate-900">
            Choose Your Language (Telugu, Hindi, Tamil, English)
          </h2>
          <LanguageSelector />
        </div>

        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          <Link
            to="/elder"
            className="flex min-h-[72px] flex-col justify-center rounded-2xl bg-blue-600 px-6 py-5 text-white shadow-md transition-colors hover:bg-blue-700"
          >
            <span className="text-2xl font-extrabold">
              {currentLanguage.elderTab}
            </span>
            <span className="mt-1 text-base text-blue-100">
              Simple, large-button interface for seniors (65+)
            </span>
          </Link>

          <Link
            to="/family"
            className="flex min-h-[72px] flex-col justify-center rounded-2xl bg-purple-600 px-6 py-5 text-white shadow-md transition-colors hover:bg-purple-700"
          >
            <span className="text-2xl font-extrabold">
              {currentLanguage.familyTab}
            </span>
            <span className="mt-1 text-base text-purple-100">
              Caregiver monitoring &amp; safety overview placeholder
            </span>
          </Link>
        </div>
      </section>

      <section
        aria-labelledby="roadmap-heading"
        className="rounded-3xl border-2 border-slate-200 bg-slate-50 p-6 sm:p-8"
      >
        <h2 id="roadmap-heading" className="text-2xl font-bold text-slate-900">
          Planned Platform Capabilities
        </h2>
        <p className="mt-2 text-base text-slate-700">
          This initial release establishes the core architecture. The following
          capabilities are planned for upcoming milestones:
        </p>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[
            'Voice-based SOS & Demo SOS simulation',
            'Emergency contact escalation',
            'Medicine reminders',
            'Daily safety check-ins',
            'Family monitoring dashboard',
            'Incident timeline & alerts',
          ].map((item) => (
            <div
              key={item}
              className="rounded-2xl border-2 border-slate-200 bg-white p-4 text-base font-semibold text-slate-900"
            >
              {item}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
