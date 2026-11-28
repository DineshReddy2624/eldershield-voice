import { createContext, useContext, useState } from 'react';
import { getLanguageConfig } from '../utils/languages';

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const [languageCode, setLanguageCode] = useState('en');
  const currentLanguage = getLanguageConfig(languageCode);

  return (
    <LanguageContext.Provider
      value={{
        languageCode,
        setLanguageCode,
        currentLanguage,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return context;
}
