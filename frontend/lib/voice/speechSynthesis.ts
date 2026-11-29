import type { LanguageCode } from "@/lib/api-types";
import { getLocaleForLanguage } from "./languageManager";

export function isSpeechSynthesisSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function stopSpeech(): void {
  if (isSpeechSynthesisSupported()) {
    window.speechSynthesis.cancel();
  }
}

export function pickVoiceForLanguage(lang: LanguageCode): SpeechSynthesisVoice | null {
  if (!isSpeechSynthesisSupported()) return null;
  const targetLocale = getLocaleForLanguage(lang).toLowerCase();
  const voices = window.speechSynthesis.getVoices();
  return (
    voices.find((v) => v.lang.toLowerCase() === targetLocale) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(lang)) ??
    null
  );
}

export function speakText(
  text: string,
  language: LanguageCode,
  rateMode: "normal" | "slow" = "normal"
): Promise<void> {
  if (!isSpeechSynthesisSupported() || !text.trim()) {
    return Promise.resolve();
  }

  stopSpeech();

  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    const locale = getLocaleForLanguage(language);
    utterance.lang = locale;
    utterance.rate = rateMode === "slow" ? 0.72 : 0.94;
    const matchedVoice = pickVoiceForLanguage(language);
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }
    utterance.onend = () => resolve();
    utterance.onerror = () => resolve();
    window.speechSynthesis.speak(utterance);
  });
}
