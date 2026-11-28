import { SUPPORTED_LANGUAGES } from '../utils/languages';
import { useLanguage } from '../context/LanguageContext';

export default function LanguageSelector() {
  const { languageCode, setLanguageCode } = useLanguage();

  return (
    <div
      role="group"
      aria-label="Select display language"
      className="flex flex-wrap gap-2"
    >
      {SUPPORTED_LANGUAGES.map((lang) => {
        const isSelected = lang.code === languageCode;
        return (
          <button
            key={lang.code}
            type="button"
            onClick={() => setLanguageCode(lang.code)}
            aria-pressed={isSelected}
            className={`min-h-[48px] rounded-xl px-4 py-2 text-base font-semibold transition-colors cursor-pointer ${
              isSelected
                ? 'bg-gradient-to-r from-blue-600 to-purple-600 text-white shadow-md'
                : 'border-2 border-slate-300 bg-white text-slate-900 hover:border-blue-600 hover:bg-blue-50'
            }`}
          >
            <span>{lang.nativeName}</span>
            <span className="ml-1.5 text-sm font-normal opacity-85">
              ({lang.name})
            </span>
          </button>
        );
      })}
    </div>
  );
}
