import type { LanguageCode } from "./api-types";

const LANG_TO_BCP47: Record<LanguageCode, string> = {
  te: "te-IN",
  hi: "hi-IN",
  ta: "ta-IN",
  en: "en-IN",
};

let currentAudio: HTMLAudioElement | null = null;
let sharedAudioCtx: AudioContext | null = null;

export function unlockAudioContext(): void {
  if (typeof window === "undefined") return;
  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (AudioCtx && !sharedAudioCtx) {
    sharedAudioCtx = new AudioCtx();
  }
  if (sharedAudioCtx?.state === "suspended") {
    sharedAudioCtx.resume().catch(() => {});
  }
  // Prime speechSynthesis on iOS/Android
  if ("speechSynthesis" in window) {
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
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.currentTime = 0;
    currentAudio = null;
  }
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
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
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = LANG_TO_BCP47[lang] ?? "en-IN";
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
