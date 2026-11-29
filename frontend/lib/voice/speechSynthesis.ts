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

export async function speakText(
  text: string,
  language: LanguageCode,
  rateMode: "normal" | "slow" = "normal"
): Promise<void> {
  if (!isSpeechSynthesisSupported() || !text.trim()) {
    return;
  }

  stopSpeech();
  const voices = await loadVoicesAsync();
  const targetLocale = getLocaleForLanguage(language).toLowerCase();
  const matchedVoice =
    voices.find((v) => v.lang.toLowerCase() === targetLocale) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(language)) ??
    null;

  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = getLocaleForLanguage(language);
    utterance.rate = rateMode === "slow" ? 0.72 : 0.94;
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }
    utterance.onend = () => resolve();
    utterance.onerror = () => resolve();
    window.speechSynthesis.speak(utterance);
  });
}
