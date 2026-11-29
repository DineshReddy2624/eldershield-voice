import type { LanguageCode } from "@/lib/api-types";
import { getLocaleForLanguage } from "./languageManager";

export interface SpeechResult {
  delivered: boolean;
  reason?: "unsupported" | "empty" | "no_voice_for_language" | "error";
  language: LanguageCode;
  voiceName?: string;
}

export interface VoiceAvailability {
  available: boolean;
  language: LanguageCode;
  locale: string;
  voiceName?: string;
  voicesLoaded: boolean;
}

export function isSpeechSynthesisSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function stopSpeech(): void {
  if (isSpeechSynthesisSupported()) {
    window.speechSynthesis.cancel();
  }
}

function loadVoicesAsync(): Promise<SpeechSynthesisVoice[]> {
  if (!isSpeechSynthesisSupported()) return Promise.resolve([]);
  const existing = window.speechSynthesis.getVoices();
  if (existing.length > 0) return Promise.resolve(existing);

  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      resolve(window.speechSynthesis.getVoices());
    }, 350);
    window.speechSynthesis.onvoiceschanged = () => {
      clearTimeout(timer);
      resolve(window.speechSynthesis.getVoices());
    };
  });
}

function findMatchingVoice(
  voices: SpeechSynthesisVoice[],
  language: LanguageCode
): SpeechSynthesisVoice | null {
  const targetLocale = getLocaleForLanguage(language).toLowerCase();
  return (
    voices.find((v) => v.lang.toLowerCase() === targetLocale) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(language)) ??
    null
  );
}

export async function checkLanguageVoiceAvailability(
  language: LanguageCode
): Promise<VoiceAvailability> {
  const locale = getLocaleForLanguage(language);
  if (!isSpeechSynthesisSupported()) {
    return { available: false, language, locale, voicesLoaded: false };
  }
  const voices = await loadVoicesAsync();
  const matched = findMatchingVoice(voices, language);
  return {
    available: Boolean(matched),
    language,
    locale,
    voiceName: matched?.name,
    voicesLoaded: voices.length > 0,
  };
}

/**
 * Speak text in the elder's selected language.
 * Never silently falls back to an English voice when te/hi/ta is selected.
 */
export async function speakText(
  text: string,
  language: LanguageCode,
  rateMode: "normal" | "slow" = "normal",
  options?: { allowFallback?: boolean }
): Promise<SpeechResult> {
  if (!isSpeechSynthesisSupported()) {
    return { delivered: false, reason: "unsupported", language };
  }
  if (!text.trim()) {
    return { delivered: false, reason: "empty", language };
  }

  stopSpeech();
  const voices = await loadVoicesAsync();
  const matchedVoice = findMatchingVoice(voices, language);

  if (language !== "en" && voices.length > 0 && !matchedVoice && !options?.allowFallback) {
    return {
      delivered: false,
      reason: "no_voice_for_language",
      language,
    };
  }

  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = getLocaleForLanguage(language);
    utterance.rate = rateMode === "slow" ? 0.72 : 0.94;
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }
    utterance.onend = () =>
      resolve({
        delivered: true,
        language,
        voiceName: matchedVoice?.name,
      });
    utterance.onerror = () =>
      resolve({
        delivered: false,
        reason: "error",
        language,
      });
    window.speechSynthesis.speak(utterance);
  });
}
