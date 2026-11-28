import { Link } from 'react-router-dom';
import LanguageSelector from '../components/LanguageSelector';
import { useLanguage } from '../context/LanguageContext';

export default function ElderHomePage() {
  const { currentLanguage } = useLanguage();

  const elderActions = [
    {
      title: currentLanguage.sosPreviewLabel,
      description: 'Future milestone: One-tap or voice-activated emergency help.',
      accent: 'border-purple-300 bg-purple-50 text-purple-950',
    },
    {
      title: currentLanguage.checkInPreviewLabel,
      description: 'Future milestone: Confirm daily well-being with your voice.',
      accent: 'border-blue-300 bg-blue-50 text-blue-950',
    },
    {
      title: currentLanguage.medicinePreviewLabel,
      description: 'Future milestone: Spoken reminders for daily medications.',
      accent: 'border-slate-300 bg-slate-50 text-slate-900',
    },
  ];

  return (
    <div className="space-y-8">
      <section
        aria-labelledby="elder-home-heading"
        className="rounded-3xl border-2 border-blue-200 bg-white p-6 shadow-sm sm:p-10"
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <span className="inline-block rounded-full bg-blue-100 px-3.5 py-1 text-sm font-bold text-blue-900">
              Elder Home Screen
            </span>
            <h1
              id="elder-home-heading"
              className="mt-3 text-3xl font-extrabold text-slate-900 sm:text-4xl"
            >
              {currentLanguage.elderGreeting}
            </h1>
          </div>
          <Link
            to="/"
            className="inline-flex min-h-[48px] items-center justify-center rounded-xl border-2 border-slate-300 bg-white px-5 py-2.5 text-base font-bold text-slate-900 hover:border-blue-600"
          >
            Back to Welcome
          </Link>
        </div>

        <div className="mt-6">
          <LanguageSelector />
        </div>

        <div className="mt-8 grid gap-5">
          {elderActions.map((action) => (
            <div
              key={action.title}
              className={`rounded-2xl border-2 p-6 ${action.accent}`}
            >
              <h2 className="text-2xl font-extrabold">{action.title}</h2>
              <p className="mt-2 text-lg font-medium opacity-90">
                {action.description}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
