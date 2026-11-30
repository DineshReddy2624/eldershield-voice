import type { LanguageCode } from "../api-types";
import { synthesizeVoiceAudioDetailed } from "../api";
import { getLocaleForLanguage } from "./languageManager";

export type AudioPlaybackState = "idle" | "synthesizing" | "playing" | "paused" | "error";

export interface PlaybackResult {
  delivered: boolean;
  reason?: "unsupported" | "empty" | "no_voice_for_language" | "playback_blocked" | "duplicate_ignored" | "cancelled" | "error";
  language: LanguageCode;
  voiceName?: string;
  provider?: string;
  format?: string;
  durationSec?: number;
  playbackStarted?: boolean;
  playbackId?: string;
}

export interface AudioPlaybackDiagnostics {
  activeTtsProvider: string | null;
  ttsRequestCount: number;
  playbackCount: number;
  duplicatePreventedCount: number;
  currentPlaybackId: string | null;
  playbackStartTime: string | null;
  playbackEndTime: string | null;
  playbackDurationMs: number | null;
  audioState: AudioPlaybackState;
  activeAudioCount: number;
  lastError: string | null;
}

export interface SpeakOptions {
  allowFallback?: boolean;
  playbackId?: string;
}

class CentralizedAudioPlaybackManager {
  private activeAudio: HTMLAudioElement | null = null;
  private activeObjectUrl: string | null = null;
  private requestSeq = 0;
  private seenPlaybackIds = new Set<string>();
  private lastCompleted: { text: string; language: LanguageCode; rateMode: "normal" | "slow"; options?: SpeakOptions } | null = null;

  private diagnostics: AudioPlaybackDiagnostics = {
    activeTtsProvider: null,
    ttsRequestCount: 0,
    playbackCount: 0,
    duplicatePreventedCount: 0,
    currentPlaybackId: null,
    playbackStartTime: null,
    playbackEndTime: null,
    playbackDurationMs: null,
    audioState: "idle",
    activeAudioCount: 0,
    lastError: null,
  };

  get currentPlaybackId(): string | null {
    return this.diagnostics.currentPlaybackId;
  }

  isSpeaking(): boolean {
    return this.diagnostics.audioState === "playing" || this.diagnostics.audioState === "synthesizing";
  }

  getDiagnostics(): AudioPlaybackDiagnostics {
    return { ...this.diagnostics };
  }

  private releaseActiveAudio(): void {
    if (this.activeAudio) {
      try {
        this.activeAudio.onplay = null;
        this.activeAudio.onended = null;
        this.activeAudio.onerror = null;
        this.activeAudio.pause();
        this.activeAudio.currentTime = 0;
      } catch {
        // Ignore cleanup errors
      }
      this.activeAudio = null;
    }
    if (this.activeObjectUrl) {
      try {
        URL.revokeObjectURL(this.activeObjectUrl);
      } catch {
        // Ignore URL revoke errors
      }
      this.activeObjectUrl = null;
    }
    this.diagnostics.activeAudioCount = 0;
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }

  stop(): void {
    this.requestSeq += 1;
    this.releaseActiveAudio();
    this.diagnostics.audioState = "idle";
    this.diagnostics.currentPlaybackId = null;
  }

  cancel(): void {
    this.stop();
  }

  pause(): void {
    if (this.activeAudio && !this.activeAudio.paused) {
      this.activeAudio.pause();
      this.diagnostics.audioState = "paused";
    } else if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.pause();
      this.diagnostics.audioState = "paused";
    }
  }

  resume(): void {
    if (this.activeAudio && this.activeAudio.paused) {
      this.activeAudio.play().catch(() => {});
      this.diagnostics.audioState = "playing";
    } else if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.resume();
      this.diagnostics.audioState = "playing";
    }
  }

  async repeatLast(): Promise<PlaybackResult> {
    if (!this.lastCompleted) {
      return { delivered: false, reason: "empty", language: "en" };
    }
    const { text, language, rateMode, options } = this.lastCompleted;
    return this.speak(text, language, rateMode, {
      ...options,
      playbackId: `repeat-${Date.now()}`,
    });
  }

  async speak(
    text: string,
    language: LanguageCode,
    rateMode: "normal" | "slow" = "normal",
    options?: SpeakOptions
  ): Promise<PlaybackResult> {
    if (typeof window === "undefined") {
      return { delivered: false, reason: "unsupported", language };
    }
    const cleanText = text.trim();
    if (!cleanText) {
      return { delivered: false, reason: "empty", language };
    }

    const playbackId = options?.playbackId ?? `pb-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    if (options?.playbackId && this.seenPlaybackIds.has(options.playbackId)) {
      this.diagnostics.duplicatePreventedCount += 1;
      return { delivered: false, reason: "duplicate_ignored", language, playbackId };
    }
    if (options?.playbackId) {
      this.seenPlaybackIds.add(options.playbackId);
      if (this.seenPlaybackIds.size > 200) {
        const first = this.seenPlaybackIds.values().next().value;
        if (first) this.seenPlaybackIds.delete(first);
      }
    }

    // Cancel any previous playback before starting new speech
    this.stop();
    const mySeq = this.requestSeq;
    this.diagnostics.currentPlaybackId = playbackId;
    this.diagnostics.audioState = "synthesizing";
    this.diagnostics.lastError = null;
    this.diagnostics.ttsRequestCount += 1;

    // 1. Prefer local backend offline TTS (Meta MMS-TTS)
    try {
      const synth = await synthesizeVoiceAudioDetailed(cleanText, language);
      if (mySeq !== this.requestSeq) {
        return { delivered: false, reason: "cancelled", language, playbackId };
      }
      if (
        synth &&
        synth.blob.size > 0 &&
        synth.format.includes("audio") &&
        synth.language === language &&
        typeof Audio !== "undefined"
      ) {
        const url = URL.createObjectURL(synth.blob);
        this.activeObjectUrl = url;
        const played = await new Promise<PlaybackResult>((resolve) => {
          const audio = new Audio(url);
          this.activeAudio = audio;
          this.diagnostics.activeAudioCount = 1;
          this.diagnostics.activeTtsProvider = synth.provider;
          let started = false;
          const startedMs = Date.now();
          audio.playbackRate = rateMode === "slow" ? 0.8 : 1.0;

          audio.onplay = () => {
            started = true;
            this.diagnostics.audioState = "playing";
            this.diagnostics.playbackStartTime = new Date().toISOString();
            this.diagnostics.playbackCount += 1;
          };
          audio.onended = () => {
            const durationSec = Number.isFinite(audio.duration) ? audio.duration : undefined;
            this.diagnostics.playbackEndTime = new Date().toISOString();
            this.diagnostics.playbackDurationMs = Date.now() - startedMs;
            this.diagnostics.audioState = "idle";
            this.releaseActiveAudio();
            if (started) {
              this.lastCompleted = { text: cleanText, language, rateMode, options };
            }
            resolve({
              delivered: started,
              reason: started ? undefined : "playback_blocked",
              language,
              voiceName: synth.provider,
              provider: synth.provider,
              format: synth.format,
              durationSec,
              playbackStarted: started,
              playbackId,
            });
          };
          audio.onerror = () => {
            this.diagnostics.audioState = "error";
            this.diagnostics.lastError = "Audio element failed to decode WAV.";
            this.releaseActiveAudio();
            resolve({
              delivered: false,
              reason: "error",
              language,
              provider: synth.provider,
              format: synth.format,
              playbackStarted: false,
              playbackId,
            });
          };

          audio.play().then(
            () => {
              started = true;
            },
            () => {
              this.diagnostics.audioState = "error";
              this.diagnostics.lastError = "Browser blocked autoplay.";
              this.releaseActiveAudio();
              resolve({
                delivered: false,
                reason: "playback_blocked",
                language,
                provider: synth.provider,
                format: synth.format,
                playbackStarted: false,
                playbackId,
              });
            }
          );
        });

        if (mySeq !== this.requestSeq) {
          return { delivered: false, reason: "cancelled", language, playbackId };
        }
        if (played.delivered || played.reason === "playback_blocked") {
          return played;
        }
      }
    } catch {
      if (mySeq !== this.requestSeq) {
        return { delivered: false, reason: "cancelled", language, playbackId };
      }
    }

    // 2. Fallback to checked browser SpeechSynthesis (never silent English fallback)
    if (!("speechSynthesis" in window)) {
      this.diagnostics.audioState = "error";
      this.diagnostics.lastError = "SpeechSynthesis unsupported.";
      return { delivered: false, reason: "unsupported", language, playbackId };
    }

    const voices = window.speechSynthesis.getVoices();
    const targetLocale = getLocaleForLanguage(language).toLowerCase();
    const matchedVoice =
      voices.find((v) => v.lang.toLowerCase() === targetLocale) ??
      voices.find((v) => v.lang.toLowerCase().startsWith(language)) ??
      null;

    if (language !== "en" && voices.length > 0 && !matchedVoice && !options?.allowFallback) {
      this.diagnostics.audioState = "error";
      this.diagnostics.lastError = `No native ${language} browser voice.`;
      return { delivered: false, reason: "no_voice_for_language", language, playbackId };
    }

    return new Promise((resolve) => {
      const utterance = new SpeechSynthesisUtterance(cleanText);
      utterance.lang = getLocaleForLanguage(language);
      utterance.rate = rateMode === "slow" ? 0.72 : 0.94;
      if (matchedVoice) utterance.voice = matchedVoice;

      this.diagnostics.activeTtsProvider = matchedVoice?.name ?? "browser_speech_synthesis";
      this.diagnostics.audioState = "playing";
      this.diagnostics.playbackStartTime = new Date().toISOString();
      this.diagnostics.playbackCount += 1;
      const startedMs = Date.now();

      utterance.onend = () => {
        this.diagnostics.playbackEndTime = new Date().toISOString();
        this.diagnostics.playbackDurationMs = Date.now() - startedMs;
        this.diagnostics.audioState = "idle";
        this.lastCompleted = { text: cleanText, language, rateMode, options };
        resolve({
          delivered: true,
          language,
          voiceName: matchedVoice?.name,
          provider: "browser_web_speech_tts",
          playbackStarted: true,
          playbackId,
        });
      };
      utterance.onerror = () => {
        this.diagnostics.audioState = "error";
        this.diagnostics.lastError = "Browser SpeechSynthesis error.";
        resolve({
          delivered: false,
          reason: "error",
          language,
          playbackStarted: false,
          playbackId,
        });
      };
      window.speechSynthesis.speak(utterance);
    });
  }
}

export const audioPlaybackManager = new CentralizedAudioPlaybackManager();
