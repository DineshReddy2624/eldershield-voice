import type { LanguageCode } from "@/lib/api-types";
import { getLocaleForLanguage } from "./languageManager";

export interface RecognitionResult {
  transcript: string;
  confidence: number;
}

interface SpeechRecognitionAlternativeLike {
  transcript: string;
  confidence: number;
}

interface SpeechRecognitionResultLike {
  0: SpeechRecognitionAlternativeLike;
  isFinal: boolean;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

export function isSpeechRecognitionSupported(): boolean {
  return getSpeechRecognitionCtor() !== null;
}

export interface RecognitionHandle {
  stop: () => void;
  promise: Promise<RecognitionResult>;
}

/**
 * Start a single-utterance Web Speech API recognition session.
 * Never fabricates transcripts on error or unsupported browsers.
 */
export function startSpeechRecognition(language: LanguageCode): RecognitionHandle {
  const Ctor = getSpeechRecognitionCtor();
  if (!Ctor) {
    return {
      stop: () => {},
      promise: Promise.reject(
        new Error("Speech recognition is not supported on this browser. Please use the buttons below.")
      ),
    };
  }

  const recognition = new Ctor();
  recognition.lang = getLocaleForLanguage(language);
  recognition.continuous = false;
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  let settled = false;

  const promise = new Promise<RecognitionResult>((resolve, reject) => {
    recognition.onresult = (event) => {
      if (settled) return;
      const first = event.results?.[0]?.[0];
      const transcript = first?.transcript?.trim() ?? "";
      const confidence = typeof first?.confidence === "number" && first.confidence > 0 ? first.confidence : 0.9;
      if (!transcript) {
        settled = true;
        reject(new Error("Could not hear clearly. Please speak again."));
        return;
      }
      settled = true;
      resolve({ transcript, confidence });
    };

    recognition.onerror = (event) => {
      if (settled) return;
      settled = true;
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        reject(new Error("Microphone permission was denied. Enable mic access or use the touch buttons."));
      } else if (event.error === "no-speech") {
        reject(new Error("No speech was heard. Tap the microphone and try again."));
      } else if (event.error === "network") {
        reject(new Error("Speech recognition requires an active internet connection in this browser."));
      } else {
        reject(new Error(`Speech recognition error (${event.error}). Please use the touch buttons.`));
      }
    };

    recognition.onend = () => {
      if (!settled) {
        settled = true;
        reject(new Error("No speech was detected. Please try again."));
      }
    };

    try {
      recognition.start();
    } catch {
      settled = true;
      reject(new Error("Could not start microphone listening."));
    }
  });

  return {
    stop: () => {
      try {
        recognition.stop();
      } catch {
        // Ignore stop errors if already ended
      }
    },
    promise,
  };
}
