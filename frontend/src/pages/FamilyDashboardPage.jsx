import { Link } from 'react-router-dom';
import StatusBanner from '../components/StatusBanner';

export default function FamilyDashboardPage({ systemStatus }) {
  const { config } = systemStatus;

  return (
    <div className="space-y-8">
      <StatusBanner status={systemStatus} />

      <section
        aria-labelledby="family-dashboard-heading"
        className="rounded-3xl border-2 border-purple-200 bg-white p-6 shadow-sm sm:p-10"
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <span className="inline-block rounded-full bg-purple-100 px-3.5 py-1 text-sm font-bold text-purple-900">
              Family &amp; Caregiver View (Placeholder)
            </span>
            <h1
              id="family-dashboard-heading"
              className="mt-3 text-3xl font-extrabold text-slate-900 sm:text-4xl"
            >
              Family Monitoring Dashboard
            </h1>
          </div>
          <Link
            to="/"
            className="inline-flex min-h-[48px] items-center justify-center rounded-xl border-2 border-slate-300 bg-white px-5 py-2.5 text-base font-bold text-slate-900 hover:border-purple-600"
          >
            Back to Welcome
          </Link>
        </div>

        <p className="mt-4 text-lg text-slate-700">
          This placeholder confirms the caregiver route, backend status
          integration, and database initialization. Incident timelines,
          emergency escalation, and live check-ins will be added in future
          phases.
        </p>

        <div className="mt-8 grid gap-4 sm:grid-cols-3">
          <div className="rounded-2xl border-2 border-slate-200 bg-slate-50 p-5">
            <p className="text-sm font-bold uppercase tracking-wide text-slate-600">
              Application Mode
            </p>
            <p className="mt-2 text-2xl font-extrabold text-purple-700">
              {config ? config.app_mode.toUpperCase() : 'DEMO'}
            </p>
          </div>

          <div className="rounded-2xl border-2 border-slate-200 bg-slate-50 p-5">
            <p className="text-sm font-bold uppercase tracking-wide text-slate-600">
              Active Database
            </p>
            <p className="mt-2 text-2xl font-extrabold text-blue-700">
              {config ? config.active_database_mode.toUpperCase() : 'SQLITE'}
            </p>
          </div>

          <div className="rounded-2xl border-2 border-slate-200 bg-slate-50 p-5">
            <p className="text-sm font-bold uppercase tracking-wide text-slate-600">
              Demo Seed Records
            </p>
            <p className="mt-2 text-2xl font-extrabold text-slate-900">
              {config ? config.demo_profiles_count : '—'}
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
