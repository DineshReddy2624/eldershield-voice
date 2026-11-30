export type RecordingPhase =
  | "initializing"
  | "listening"
  | "detecting_speech"
  | "still_listening"
  | "processing";

export interface RecorderConfig {
  initialWindowMs?: number;
  maxDurationMs?: number;
  silenceDurationMs?: number;
  trailingBufferMs?: number;
  minSpeechDurationMs?: number;
  speechThresholdRms?: number;
  onRecordingStarted?: () => void;
  onCountdownTick?: (remainingSeconds: number) => void;
  onDurationTick?: (elapsedMs: number) => void;
  onPhaseChange?: (phase: RecordingPhase) => void;
}

export interface RecordedAudioResult {
  blob: Blob;
  hadSpeech: boolean;
  durationMs: number;
}

export interface AudioRecordingHandle {
  stop: () => void;
  promise: Promise<RecordedAudioResult>;
}

export const DEFAULT_RECORDER_CONFIG = {
  initialWindowMs: 20_000,
  maxDurationMs: 30_000,
  silenceDurationMs: 2_500,
  trailingBufferMs: 450,
  minSpeechDurationMs: 500,
  speechThresholdRms: 0.012,
} as const;

let activeRecorderCount = 0;
let activeStreamCount = 0;
let activeStopCallback: (() => void) | null = null;
let lastRecordingDurationMs: number | null = null;

export function getRecorderDiagnostics(): {
  activeRecorderCount: number;
  activeStreamCount: number;
  lastRecordingDurationMs: number | null;
} {
  return {
    activeRecorderCount,
    activeStreamCount,
    lastRecordingDurationMs,
  };
}

/**
 * Record microphone audio with adaptive noise-floor VAD and trailing buffer.
 * - Resumes suspended AudioContext and calibrates ambient noise floor.
 * - Preserves natural pauses between words/clauses; waits for end-of-speech silence + trailing buffer.
 */
export function startElderlyAudioRecording(config: RecorderConfig = {}): AudioRecordingHandle {
  const initialWindowMs = config.initialWindowMs ?? DEFAULT_RECORDER_CONFIG.initialWindowMs;
  const maxDurationMs = config.maxDurationMs ?? DEFAULT_RECORDER_CONFIG.maxDurationMs;
  const silenceDurationMs = config.silenceDurationMs ?? DEFAULT_RECORDER_CONFIG.silenceDurationMs;
  const trailingBufferMs = config.trailingBufferMs ?? DEFAULT_RECORDER_CONFIG.trailingBufferMs;
  const minSpeechDurationMs = config.minSpeechDurationMs ?? DEFAULT_RECORDER_CONFIG.minSpeechDurationMs;
  const baseThresholdRms = config.speechThresholdRms ?? DEFAULT_RECORDER_CONFIG.speechThresholdRms;

  let recorder: MediaRecorder | null = null;
  let stream: MediaStream | null = null;
  let audioCtx: AudioContext | null = null;
  let stopped = false;
  let stoppingWithTrail = false;
  let maxTimer: ReturnType<typeof setTimeout> | null = null;
  let initialTimer: ReturnType<typeof setTimeout> | null = null;
  let monitorTimer: ReturnType<typeof setInterval> | null = null;
  let countdownTimer: ReturnType<typeof setInterval> | null = null;
  let trailingTimer: ReturnType<typeof setTimeout> | null = null;

  const cleanupTimers = () => {
    if (maxTimer) clearTimeout(maxTimer);
    if (initialTimer) clearTimeout(initialTimer);
    if (monitorTimer) clearInterval(monitorTimer);
    if (countdownTimer) clearInterval(countdownTimer);
    if (trailingTimer) clearTimeout(trailingTimer);
    maxTimer = null;
    initialTimer = null;
    monitorTimer = null;
    countdownTimer = null;
    trailingTimer = null;
  };

  if (activeStopCallback) {
    activeStopCallback();
    activeStopCallback = null;
  }

  const finalizeStop = () => {
    if (stopped) return;
    stopped = true;
    cleanupTimers();
    config.onPhaseChange?.("processing");
    if (activeStopCallback === stopFn) activeStopCallback = null;
    if (recorder && recorder.state !== "inactive") {
      try {
        if (typeof recorder.requestData === "function") {
          recorder.requestData();
        }
        recorder.stop();
      } catch {
        // Ignore stop errors if already ended
      }
    }
  };

  const stopFn = () => {
    finalizeStop();
  };
  activeStopCallback = stopFn;

  config.onPhaseChange?.("initializing");

  const promise = new Promise<RecordedAudioResult>(async (resolve, reject) => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      activeStreamCount += 1;
      const chunks: BlobPart[] = [];
      recorder = new MediaRecorder(stream);
      activeRecorderCount += 1;

      let startedAt = 0;
      let hadSpeech = false;
      let firstSpeechAt = 0;
      let lastSpeechAt = 0;
      let noiseSamples: number[] = [];
      let adaptiveThreshold = baseThresholdRms;
      let analyser: AnalyserNode | null = null;
      let timeDomainData: Uint8Array<ArrayBuffer> | null = null;

      if (typeof AudioContext !== "undefined") {
        try {
          audioCtx = new AudioContext();
          if (audioCtx.state === "suspended") {
            await audioCtx.resume().catch(() => {});
          }
          const source = audioCtx.createMediaStreamSource(stream);
          analyser = audioCtx.createAnalyser();
          analyser.fftSize = 1024;
          source.connect(analyser);
          timeDomainData = new Uint8Array(new ArrayBuffer(analyser.fftSize));
        } catch {
          analyser = null;
        }
      }

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunks.push(ev.data);
      };

      recorder.onstop = () => {
        cleanupTimers();
        if (activeStopCallback === stopFn) activeStopCallback = null;
        activeRecorderCount = Math.max(0, activeRecorderCount - 1);
        activeStreamCount = Math.max(0, activeStreamCount - 1);
        stream?.getTracks().forEach((tr) => tr.stop());
        if (audioCtx && audioCtx.state !== "closed") {
          audioCtx.close().catch(() => {});
        }
        const blob = new Blob(chunks, {
          type: recorder?.mimeType || "audio/webm",
        });
        const durationMs = startedAt > 0 ? Date.now() - startedAt : 0;
        lastRecordingDurationMs = durationMs;
        resolve({ blob, hadSpeech, durationMs });
      };

      recorder.onerror = () => {
        cleanupTimers();
        if (activeStopCallback === stopFn) activeStopCallback = null;
        activeRecorderCount = Math.max(0, activeRecorderCount - 1);
        activeStreamCount = Math.max(0, activeStreamCount - 1);
        stream?.getTracks().forEach((tr) => tr.stop());
        if (audioCtx && audioCtx.state !== "closed") {
          audioCtx.close().catch(() => {});
        }
        reject(new Error("Microphone recording failed. Please try again."));
      };

      recorder.start(250);
      startedAt = Date.now();
      lastSpeechAt = startedAt;
      config.onRecordingStarted?.();
      config.onPhaseChange?.("listening");

      const totalWindowSec = Math.ceil(maxDurationMs / 1000);
      config.onCountdownTick?.(totalWindowSec);

      countdownTimer = setInterval(() => {
        const elapsed = Date.now() - startedAt;
        config.onDurationTick?.(elapsed);
        const limitMs = hadSpeech ? maxDurationMs : initialWindowMs;
        const remaining = Math.max(0, Math.ceil((limitMs - elapsed) / 1000));
        config.onCountdownTick?.(remaining);
      }, 400);

      initialTimer = setTimeout(() => {
        if (!hadSpeech) {
          finalizeStop();
        }
      }, initialWindowMs);

      maxTimer = setTimeout(() => {
        finalizeStop();
      }, maxDurationMs);

      if (analyser && timeDomainData) {
        monitorTimer = setInterval(() => {
          if (!analyser || !timeDomainData || stopped) return;
          analyser.getByteTimeDomainData(timeDomainData);
          let sumSq = 0;
          for (let i = 0; i < timeDomainData.length; i += 1) {
            const norm = (timeDomainData[i] - 128) / 128;
            sumSq += norm * norm;
          }
          const rms = Math.sqrt(sumSq / timeDomainData.length);
          const now = Date.now();

          // Calibrate ambient noise floor during first 450ms before speech
          if (!hadSpeech && now - startedAt <= 450) {
            noiseSamples.push(rms);
            const avgNoise = noiseSamples.reduce((a, b) => a + b, 0) / noiseSamples.length;
            adaptiveThreshold = Math.min(0.045, Math.max(baseThresholdRms, avgNoise * 2.2));
          }

          if (rms >= adaptiveThreshold) {
            if (!hadSpeech) {
              firstSpeechAt = now;
            }
            hadSpeech = true;
            lastSpeechAt = now;
            if (stoppingWithTrail && trailingTimer) {
              clearTimeout(trailingTimer);
              trailingTimer = null;
              stoppingWithTrail = false;
            }
            config.onPhaseChange?.("detecting_speech");
          } else if (hadSpeech) {
            config.onPhaseChange?.("still_listening");
            if (
              !stoppingWithTrail &&
              now - firstSpeechAt >= minSpeechDurationMs &&
              now - lastSpeechAt >= silenceDurationMs
            ) {
              stoppingWithTrail = true;
              trailingTimer = setTimeout(() => {
                finalizeStop();
              }, trailingBufferMs);
            }
          }
        }, 120);
      }
    } catch (err) {
      cleanupTimers();
      stream?.getTracks().forEach((tr) => tr.stop());
      if (audioCtx && audioCtx.state !== "closed") {
        audioCtx.close().catch(() => {});
      }
      reject(err);
    }
  });

  return { stop: stopFn, promise };
}
