import type { LanguageCode } from "./api-types";
import { audioPlaybackManager } from "./voice/audioPlaybackManager";
import { isSpeechRecognitionSupported, startSpeechRecognition } from "./voice/speechRecognition";

let sharedAudioCtx: AudioContext | null = null;
let cachedVoices: SpeechSynthesisVoice[] = [];

function refreshVoices(): SpeechSynthesisVoice[] {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return [];
  cachedVoices = window.speechSynthesis.getVoices();
  return cachedVoices;
}

export function hasSpeechRecognition(): boolean {
  return isSpeechRecognitionSupported();
}

export async function captureSpeechTranscript(
  language: LanguageCode,
  _timeoutMs = 7000
): Promise<string> {
  const handle = startSpeechRecognition(language);
  const res = await handle.promise;
  return res.transcript;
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

export function playReminderChime(): void {
  if (typeof window === "undefined") return;
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = sharedAudioCtx ?? new AudioCtx();
    sharedAudioCtx = ctx;
    if (ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
    const now = ctx.currentTime;
    [523.25, 659.25].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now + idx * 0.22);
      gain.gain.setValueAtTime(0.25, now + idx * 0.22);
      gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.22 + 0.35);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + idx * 0.22);
      osc.stop(now + idx * 0.22 + 0.36);
    });
  } catch {
    // Ignore audio context errors if blocked before user gesture
  }
}

export function stopSpeaking(): void {
  audioPlaybackManager.stop();
}

/**
 * Single playback queue delegated to centralized AudioPlaybackManager.
 */
export async function speakLine(
  text: string,
  _audioSrc: string | null | undefined,
  lang: LanguageCode
): Promise<void> {
  if (typeof window === "undefined") return;
  await audioPlaybackManager.speak(text, lang, "normal");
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
