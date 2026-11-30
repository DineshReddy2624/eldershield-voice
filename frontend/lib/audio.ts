import type { LanguageCode } from "./api-types";

const LANG_TO_BCP47: Record<LanguageCode, string> = {
  te: "te-IN",
  hi: "hi-IN",
  ta: "ta-IN",
  en: "en-IN",
};

let currentAudio: HTMLAudioElement | null = null;
let sharedAudioCtx: AudioContext | null = null;
let cachedVoices: SpeechSynthesisVoice[] = [];

function refreshVoices(): SpeechSynthesisVoice[] {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return [];
  cachedVoices = window.speechSynthesis.getVoices();
  return cachedVoices;
}

export function unlockAudioContext(): void {
  if (typeof window === "undefined") return;
  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (AudioCtx && !sharedAudioCtx) {
    sharedAudioCtx = new AudioCtx();
  }
  if (sharedAudioCtx?.state === "suspended") {
    sharedAudioCtx.resume().catch(() => {});
  }
  if ("speechSynthesis" in window) {
    refreshVoices();
    window.speechSynthesis.onvoiceschanged = () => {
      refreshVoices();
    };
    window.speechSynthesis.cancel();
  }
}

export function stopSpeaking(): void {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.currentTime = 0;
    currentAudio = null;
  }
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

function pickVoiceForLang(bcp47: string): SpeechSynthesisVoice | null {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
  const voices = cachedVoices.length ? cachedVoices : refreshVoices();
  if (!voices.length) return null;
  const target = bcp47.toLowerCase();
  const shortCode = target.split("-")[0];

  return (
    voices.find((v) => v.lang.toLowerCase() === target) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(`${shortCode}-`)) ??
    voices.find((v) => v.lang.toLowerCase() === shortCode) ??
    null
  );
}

/**
 * Single playback queue: any new spoken line immediately replaces the previous one.
 * Falls back to browser speechSynthesis when backend TTS audio is missing or fails.
 */
export async function speakLine(
  text: string,
  audioSrc: string | null | undefined,
  lang: LanguageCode
): Promise<void> {
  if (typeof window === "undefined") return;
  stopSpeaking();

  if (audioSrc) {
    try {
      const audio = new Audio(audioSrc);
      currentAudio = audio;
      await audio.play();
      return;
    } catch {
      currentAudio = null;
    }
  }

  if ("speechSynthesis" in window && text.trim()) {
    const bcp47 = LANG_TO_BCP47[lang] ?? "en-IN";
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = bcp47;
    const matchedVoice = pickVoiceForLang(bcp47);
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }
    utterance.rate = 0.92;
    window.speechSynthesis.speak(utterance);
  }
}

export function getPreferredRecorderMimeType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/mp4",
    "audio/ogg;codecs=opus",
  ];
  for (const mime of candidates) {
    if (MediaRecorder.isTypeSupported(mime)) {
      return mime;
    }
  }
  return "";
}

export interface RecordedClip {
  blob: Blob;
  mimeType: string;
}

export function hasSpeechRecognition(): boolean {
  if (typeof window === "undefined") return false;
  const win = window as unknown as {
    SpeechRecognition?: unknown;
    webkitSpeechRecognition?: unknown;
  };
  return Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
}

/**
 * Captures a single spoken transcript using Web Speech API (Chrome Android/Desktop)
 * in the elder's chosen language (te-IN, hi-IN, ta-IN, en-IN).
 * Returns "" if SpeechRecognition is unavailable or times out.
 */
export function captureSpeechTranscript(
  lang: LanguageCode,
  timeoutMs = 7000
): Promise<string> {
  if (typeof window === "undefined") return Promise.resolve("");
  const win = window as unknown as {
    SpeechRecognition?: new () => {
      lang: string;
      interimResults: boolean;
      maxAlternatives: number;
      onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
      onerror: (() => void) | null;
      onend: (() => void) | null;
      start: () => void;
      stop: () => void;
    };
    webkitSpeechRecognition?: new () => {
      lang: string;
      interimResults: boolean;
      maxAlternatives: number;
      onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
      onerror: (() => void) | null;
      onend: (() => void) | null;
      start: () => void;
      stop: () => void;
    };
  };

  const Rec = win.SpeechRecognition || win.webkitSpeechRecognition;
  if (!Rec) return Promise.resolve("");

  return new Promise((resolve) => {
    let settled = false;
    let latestTranscript = "";
    const finish = (text: string) => {
      if (settled) return;
      settled = true;
      resolve(text.trim());
    };

    try {
      const rec = new Rec();
      rec.lang = LANG_TO_BCP47[lang] ?? "en-IN";
      rec.interimResults = true;
      rec.maxAlternatives = 1;

      const timer = setTimeout(() => {
        try {
          rec.stop();
        } catch {}
        finish(latestTranscript);
      }, timeoutMs);

      rec.onresult = (event) => {
        const idx = event.results.length - 1;
        if (idx >= 0) {
          latestTranscript = event.results[idx]?.[0]?.transcript ?? latestTranscript;
        }
      };
      rec.onerror = () => {
        clearTimeout(timer);
        finish(latestTranscript);
      };
      rec.onend = () => {
        clearTimeout(timer);
        finish(latestTranscript);
      };
      rec.start();
    } catch {
      finish("");
    }
  });
}

export interface RecorderHandle {
  stop: () => void;
  result: Promise<RecordedClip>;
}

/**
 * Records from microphone with silence auto-stop (~1.5s) and 8s max duration.
 */
export async function startVoiceRecording(options?: {
  silenceMs?: number;
  maxMs?: number;
}): Promise<RecorderHandle> {
  const silenceMs = options?.silenceMs ?? 1500;
  const maxMs = options?.maxMs ?? 8000;

  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const mimeType = getPreferredRecorderMimeType();
  const recorder = mimeType
    ? new MediaRecorder(stream, { mimeType })
    : new MediaRecorder(stream);

  const chunks: BlobPart[] = [];
  let stopped = false;

  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  const analyserCtx = AudioCtx ? new AudioCtx() : null;
  let rafId = 0;
  let maxTimer: ReturnType<typeof setTimeout> | null = null;

  const cleanup = () => {
    if (rafId) cancelAnimationFrame(rafId);
    if (maxTimer) clearTimeout(maxTimer);
    stream.getTracks().forEach((t) => t.stop());
    analyserCtx?.close().catch(() => {});
  };

  const stop = () => {
    if (stopped) return;
    stopped = true;
    if (recorder.state !== "inactive") {
      recorder.stop();
    }
  };

  const result = new Promise<RecordedClip>((resolve, reject) => {
    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) chunks.push(e.data);
    };
    recorder.onerror = () => {
      cleanup();
      reject(new Error("Recording failed"));
    };
    recorder.onstop = () => {
      const actualMime = recorder.mimeType || mimeType || "audio/webm";
      const blob = new Blob(chunks, { type: actualMime });
      cleanup();
      resolve({ blob, mimeType: actualMime });
    };
  });

  recorder.start();

  maxTimer = setTimeout(stop, maxMs);

  // Silence detection via RMS amplitude
  if (analyserCtx) {
    const source = analyserCtx.createMediaStreamSource(stream);
    const analyser = analyserCtx.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);
    const buffer = new Uint8Array(analyser.fftSize);
    let lastSoundAt = performance.now();

    const checkSilence = () => {
      if (stopped) return;
      analyser.getByteTimeDomainData(buffer);
      let sumSquares = 0;
      for (let i = 0; i < buffer.length; i++) {
        const normalized = (buffer[i] - 128) / 128;
        sumSquares += normalized * normalized;
      }
      const rms = Math.sqrt(sumSquares / buffer.length);
      const now = performance.now();
      if (rms > 0.025) {
        lastSoundAt = now;
      } else if (now - lastSoundAt >= silenceMs) {
        stop();
        return;
      }
      rafId = requestAnimationFrame(checkSilence);
    };
    rafId = requestAnimationFrame(checkSilence);
  }

  return { stop, result };
}

/**
 * Keeps the elder screen awake while visible. Fails silently if unsupported.
 */
export async function requestWakeLock(): Promise<() => void> {
  if (typeof navigator === "undefined" || !("wakeLock" in navigator)) {
    return () => {};
  }
  try {
    const sentinel = await navigator.wakeLock.request("screen");
    return () => {
      sentinel.release().catch(() => {});
    };
  } catch {
    return () => {};
  }
}
