import Navbar from '../components/Navbar';

export default function MainLayout({ children, isDemoMode = true }) {
  return (
    <div className="flex min-h-screen flex-col bg-white text-slate-900">
      <Navbar isDemoMode={isDemoMode} />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        {children}
      </main>
      <footer className="border-t-2 border-slate-200 bg-slate-50">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-6 text-sm font-medium text-slate-600 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>ElderShield Voice — Initial Technical Foundation</p>
          <p>Languages: Telugu • Hindi • Tamil • English (Fallback)</p>
        </div>
      </footer>
    </div>
  );
}
