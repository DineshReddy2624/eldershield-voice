import type { LanguageCode } from "@/lib/api-types";

export interface LanguageOption {
  code: LanguageCode;
  locale: "en-IN" | "te-IN" | "hi-IN" | "ta-IN";
  name: string;
  nativeName: string;
}

export const SUPPORTED_LANGUAGES: LanguageOption[] = [
  { code: "en", locale: "en-IN", name: "English", nativeName: "English" },
  { code: "te", locale: "te-IN", name: "Telugu", nativeName: "తెలుగు" },
  { code: "hi", locale: "hi-IN", name: "Hindi", nativeName: "हिन्दी" },
  { code: "ta", locale: "ta-IN", name: "Tamil", nativeName: "தமிழ்" },
];

export function getLocaleForLanguage(lang: LanguageCode): "en-IN" | "te-IN" | "hi-IN" | "ta-IN" {
  return SUPPORTED_LANGUAGES.find((l) => l.code === lang)?.locale ?? "en-IN";
}

export function getLanguageOption(lang: LanguageCode): LanguageOption {
  return SUPPORTED_LANGUAGES.find((l) => l.code === lang) ?? SUPPORTED_LANGUAGES[0];
}
