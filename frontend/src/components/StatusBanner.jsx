export default function StatusBanner({ status }) {
  const { loading, connected, config } = status;

  if (loading) {
    return (
      <div
        role="status"
        className="rounded-2xl border-2 border-slate-200 bg-slate-50 px-5 py-4 text-base font-medium text-slate-700"
      >
        Checking ElderShield Voice backend connection...
      </div>
    );
  }

  return (
    <div
      role="status"
      className={`flex flex-col gap-3 rounded-2xl border-2 px-5 py-4 sm:flex-row sm:items-center sm:justify-between ${
        connected
          ? 'border-blue-200 bg-blue-50/70 text-slate-900'
          : 'border-amber-300 bg-amber-50 text-amber-950'
      }`}
    >
      <div className="flex items-center gap-3">
        <span
          className={`h-3.5 w-3.5 shrink-0 rounded-full ${
            connected ? 'bg-blue-600' : 'bg-amber-600'
          }`}
          aria-hidden="true"
        />
        <p className="text-base font-semibold">
          {connected
            ? 'Backend API Connected (Healthy)'
            : 'Frontend Preview Mode (Backend not reachable yet)'}
        </p>
      </div>

      {connected && config && (
        <div className="flex flex-wrap gap-2 text-sm font-semibold">
          <span className="rounded-lg border border-purple-200 bg-white px-3 py-1 text-purple-900">
            Mode: {config.app_mode?.toUpperCase()}
          </span>
          <span className="rounded-lg border border-blue-200 bg-white px-3 py-1 text-blue-900">
            DB: {config.active_database_mode?.toUpperCase()}
          </span>
        </div>
      )}
    </div>
  );
}
