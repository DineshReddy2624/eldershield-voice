"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Mic, MicOff } from "lucide-react";
import {
  cancelVoiceAction,
  confirmVoiceAction,
  getVoiceProviders,
  postVoiceDiagnostic,
  sendVoiceCommand,
  transcribeVoiceAudio,
  type VoiceCommandResponse,
} from "@/lib/api";
import { startElderlyAudioRecording } from "@/lib/voice/audioRecorder";
import { audioPlaybackManager } from "@/lib/voice/audioPlaybackManager";
import { getLocaleForLanguage } from "@/lib/voice/languageManager";
import { buildNoSpeechRetrySpeech } from "@/lib/voice/reminderPrompts";
import {
  isSpeechRecognitionSupported,
  startSpeechRecognition,
  type RecognitionHandle,
} from "@/lib/voice/speechRecognition";
import {
  checkLanguageVoiceAvailability,
  speakText,
  stopSpeech,
} from "@/lib/voice/speechSynthesis";
import {
  initialVoiceUiSession,
  type VoiceUiSession,
} from "@/lib/voice/voiceSessionManager";
import { getMessages } from "@/lib/i18n";
import { useElderStore } from "@/lib/store";
import { VoiceControls } from "./VoiceControls";
import { VoiceStatus } from "./VoiceStatus";

interface VoiceAssistantProps {
  elderNumericId?: number;
  autoListenKey?: number;
  activeMedicineLogId?: number;
  activeScheduleId?: number;
  activeQuestion?: string;
  onActionCompleted?: (res: VoiceCommandResponse) => void;
}

export function VoiceAssistant({
  elderNumericId,
  autoListenKey = 0,
  activeMedicineLogId,
  activeScheduleId,
  activeQuestion,
  onActionCompleted,
}: VoiceAssistantProps) {
  const router = useRouter();
  const language = useElderStore((s) => s.language);
  const setLanguage = useElderStore((s) => s.setLanguage);
  const t = getMessages(language);

  const [session, setSession] = useState<VoiceUiSession>(initialVoiceUiSession);
  const [speechSupported, setSpeechSupported] = useState<boolean>(true);
  const [localAsrAvailable, setLocalAsrAvailable] = useState<boolean>(false);
  const [localTtsAvailable, setLocalTtsAvailable] = useState<boolean>(false);
  const [voiceWarning, setVoiceWarning] = useState<string | null>(null);
  const [allowVoiceFallback, setAllowVoiceFallback] = useState<boolean>(false);
  const [countdownSec, setCountdownSec] = useState<number | null>(null);
  const [recordedSec, setRecordedSec] = useState<number>(0);
  const handleRef = useRef<RecognitionHandle | null>(null);
  const autoRetryCountRef = useRef<number>(0);
  const requestSeqRef = useRef<number>(0);

  useEffect(() => {
    const browserAsr = isSpeechRecognitionSupported();
    const canRecord =
      typeof navigator !== "undefined" &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof MediaRecorder !== "undefined";
    setSpeechSupported(browserAsr);
    getVoiceProviders()
      .then((info) => {
        const hasLocalAsr = info.default_asr === "faster_whisper";
        const hasLocalTts = info.default_tts === "mms_tts" || info.default_tts === "piper_tts";
        setLocalAsrAvailable(hasLocalAsr);
        setLocalTtsAvailable(hasLocalTts);
        if (hasLocalAsr && canRecord) {
          setSpeechSupported(true);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    setAllowVoiceFallback(false);
    if (localTtsAvailable) {
      setVoiceWarning(null);
      return;
    }
    checkLanguageVoiceAvailability(language).then((avail) => {
      if (cancelled) return;
      if (!avail.available && avail.voicesLoaded && language !== "en") {
        setVoiceWarning(
          `No native ${avail.locale} voice pack is installed on this browser. Silent English fallback is disabled.`
        );
      } else {
        setVoiceWarning(null);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [language, localTtsAvailable]);

  useEffect(() => {
    return () => {
      handleRef.current?.stop();
    };
  }, []);

  useEffect(() => {
    if (autoListenKey <= 0 || !speechSupported) return;
    if (session.state === "listening" || handleRef.current) return;
    autoRetryCountRef.current = 0;
    const delayTimer = setTimeout(() => {
      handleMicToggle(true);
    }, 1000);
    return () => clearTimeout(delayTimer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoListenKey]);

  async function applyBackendResponse(res: VoiceCommandResponse, transcriptForDiag?: string) {
    if (res.language && res.language !== language) {
      setLanguage(res.language);
    }

    const needsClarification = res.intent === "UNKNOWN" || res.intent === "AMBIGUOUS";
    const nextState =
      res.state === "SOS_ACTIVE"
        ? "sos_active"
        : res.requires_confirmation
          ? "confirmation_required"
          : needsClarification
            ? "needs_clarification"
            : "speaking";

    setSession((prev) => ({
      ...prev,
      state: nextState,
      lastReply: res.reply_text,
      pendingAction: res.pending_action ?? null,
      speechRate: res.speech_rate,
      errorMessage: needsClarification ? "I heard you, but I need clarification." : null,
    }));

    if (!needsClarification) {
      onActionCompleted?.(res);
    }

    const ttsRes = await speakText(
      res.reply_text,
      res.language || language,
      res.speech_rate,
      { allowFallback: allowVoiceFallback }
    );
    if (!ttsRes.delivered && ttsRes.reason === "no_voice_for_language") {
      setVoiceWarning(
        `No native voice installed for ${res.language || language}. Text response is shown below.`
      );
    }

    if (elderNumericId) {
      const actionResultSummary = res.action_result ? JSON.stringify(res.action_result) : undefined;
      const synced = Boolean(
        res.action_result &&
          ("medicine_log_id" in res.action_result ||
            "checkin_id" in res.action_result ||
            "incident_id" in res.action_result)
      );
      postVoiceDiagnostic({
        elder_id: elderNumericId,
        language,
        schedule_id: activeScheduleId,
        tts_provider: ttsRes.provider ?? ttsRes.voiceName,
        tts_playback_started: Boolean(ttsRes.delivered),
        tts_error: ttsRes.delivered ? undefined : ttsRes.reason,
        recording_started: true,
        transcript: transcriptForDiag,
        intent: res.intent,
        confidence: res.confidence,
        conversation_state: res.state,
        action_executed: !needsClarification && !res.requires_confirmation,
        backend_action_result: actionResultSummary,
        dashboard_synced: synced,
        response_language: res.language || language,
        failure_stage: needsClarification ? "intent_engine" : undefined,
      });
    }

    setSession((prev) => ({
      ...prev,
      state:
        prev.state === "speaking"
          ? res.requires_confirmation
            ? "confirmation_required"
            : "completed"
          : prev.state,
    }));

    if (res.navigation_target) {
      router.push(res.navigation_target);
      return;
    }

    // Continuous human-like voice turn: auto-listen again if assistant asked a follow-up or clarification
    const shouldContinueTurn =
      speechSupported &&
      (res.requires_confirmation || needsClarification || res.intent === "MEDICINE_STATUS");
    if (shouldContinueTurn) {
      setTimeout(() => {
        if (!handleRef.current) {
          handleMicToggle(true);
        }
      }, 1000);
    }
  }

  async function handleMicToggle(isAutoTriggered = false) {
    if (audioPlaybackManager.isSpeaking()) {
      return;
    }
    if (
      session.state === "listening" ||
      session.state === "detecting_speech" ||
      session.state === "still_listening"
    ) {
      handleRef.current?.stop();
      return;
    }
    if (!isAutoTriggered) {
      autoRetryCountRef.current = 0;
    }

    const reqSeq = ++requestSeqRef.current;
    stopSpeech();
    setCountdownSec(null);
    setRecordedSec(0);
    setSession((prev) => ({
      ...prev,
      state: "initializing_mic",
      errorMessage: null,
    }));

    const useLocalRecording =
      localAsrAvailable &&
      typeof navigator !== "undefined" &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof MediaRecorder !== "undefined";

    let asrProviderUsed: string | undefined;
    let detectedLangUsed: string | undefined;
    let asrDurationMs: number | undefined;
    let recStartedAt: string | undefined;
    let recEndedAt: string | undefined;
    let recDurationMs: number | undefined;

    const rec: RecognitionHandle = useLocalRecording
      ? (() => {
          const recording = startElderlyAudioRecording({
            onRecordingStarted: () => {
              recStartedAt = new Date().toISOString();
            },
            onCountdownTick: (sec) => setCountdownSec(sec),
            onDurationTick: (ms) => setRecordedSec(Math.floor(ms / 1000)),
            onPhaseChange: (phase) => {
              if (requestSeqRef.current !== reqSeq) return;
              const uiState =
                phase === "initializing"
                  ? "initializing_mic"
                  : phase === "detecting_speech"
                    ? "detecting_speech"
                    : phase === "still_listening"
                      ? "still_listening"
                      : phase === "processing"
                        ? "transcribing"
                        : "listening";
              setSession((prev) => ({ ...prev, state: uiState }));
            },
          });
          const promise = (async () => {
            const recorded = await recording.promise;
            recEndedAt = new Date().toISOString();
            recDurationMs = recorded.durationMs;
            setCountdownSec(null);
            setSession((prev) => ({ ...prev, state: "transcribing" }));
            let tr;
            try {
              tr = await transcribeVoiceAudio(recorded.blob, language, elderNumericId);
            } catch (networkErr) {
              const err = new Error(
                networkErr instanceof Error
                  ? `Network or server error: ${networkErr.message}`
                  : "Network error while transcribing."
              );
              (err as Error & { code?: string }).code = "network_error";
              throw err;
            }
            asrProviderUsed = tr.provider;
            detectedLangUsed = tr.detected_language;
            asrDurationMs = tr.processing_time_ms;
            if (!tr.text.trim()) {
              const err = new Error("No speech was detected.");
              (err as Error & { code?: string }).code = "no_speech";
              throw err;
            }
            return { transcript: tr.text, confidence: 0.9 };
          })();
          return { stop: recording.stop, promise };
        })()
      : startSpeechRecognition(language);

    handleRef.current = rec;

    try {
      const { transcript, confidence } = await rec.promise;
      if (requestSeqRef.current !== reqSeq) return;
      handleRef.current = null;
      setCountdownSec(null);

      setSession((prev) => ({
        ...prev,
        state: "understanding",
        lastTranscript: transcript,
      }));

      const requestId =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

      let res: VoiceCommandResponse;
      try {
        res = await sendVoiceCommand({
          transcript,
          locale: getLocaleForLanguage(language),
          confidence,
          elder_id: elderNumericId,
          active_medicine_log_id: activeMedicineLogId,
          active_question: activeQuestion,
          client_request_id: requestId,
        });
      } catch (cmdErr) {
        const cmdMsg = cmdErr instanceof Error ? cmdErr.message : "Could not complete that request.";
        setSession((prev) => ({
          ...prev,
          state: "action_failed",
          lastTranscript: transcript,
          errorMessage: cmdMsg,
        }));
        return;
      }

      if (elderNumericId && asrProviderUsed) {
        postVoiceDiagnostic({
          elder_id: elderNumericId,
          language,
          schedule_id: activeScheduleId,
          recording_started: true,
          recording_started_at: recStartedAt,
          recording_ended_at: recEndedAt,
          recording_duration_ms: recDurationMs,
          asr_provider: asrProviderUsed,
          detected_language: detectedLangUsed,
          transcription_duration_ms: asrDurationMs,
          transcript,
          intent: res.intent,
          confidence: res.confidence,
          conversation_state: res.state,
          response_language: res.language,
        });
      }

      await applyBackendResponse(res, transcript);
    } catch (err) {
      handleRef.current = null;
      setCountdownSec(null);
      const code = (err as Error & { code?: string })?.code;
      const msg = err instanceof Error ? err.message : "Voice command failed.";

      if (code === "no_speech" && autoRetryCountRef.current < 2) {
        autoRetryCountRef.current += 1;
        setSession((prev) => ({
          ...prev,
          state: "speaking",
          errorMessage: msg,
        }));
        await speakText(buildNoSpeechRetrySpeech(language), language, session.speechRate, {
          allowFallback: allowVoiceFallback,
        });
        setTimeout(() => {
          handleMicToggle(true);
        }, 1200);
        return;
      }

      if (elderNumericId) {
        postVoiceDiagnostic({
          elder_id: elderNumericId,
          language,
          schedule_id: activeScheduleId,
          recording_started: code !== "network_error",
          failure_stage: code === "network_error" ? "network" : "asr",
          details: msg,
        });
      }

      setSession((prev) => ({
        ...prev,
        state: code === "network_error" ? "action_failed" : "asr_failed",
        errorMessage: msg,
      }));
    }
  }

  async function handleRepeat() {
    if (!session.lastReply) return;
    setSession((prev) => ({ ...prev, state: "speaking" }));
    await audioPlaybackManager.repeatLast();
    setSession((prev) => ({
      ...prev,
      state: prev.pendingAction ? "confirmation_required" : "completed",
    }));
  }

  async function handleToggleSlow() {
    const nextRate: "normal" | "slow" = session.speechRate === "slow" ? "normal" : "slow";
    setSession((prev) => ({
      ...prev,
      speechRate: nextRate,
    }));
    if (nextRate === "slow" && session.lastReply) {
      setSession((prev) => ({ ...prev, state: "speaking" }));
      await speakText(session.lastReply, language, "slow", {
        allowFallback: allowVoiceFallback,
      });
      setSession((prev) => ({
        ...prev,
        state: prev.pendingAction ? "confirmation_required" : "completed",
      }));
    }
  }

  async function handleConfirm() {
    setSession((prev) => ({ ...prev, state: "processing" }));
    try {
      const res = await confirmVoiceAction(elderNumericId);
      await applyBackendResponse(res);
    } catch (err) {
      setSession((prev) => ({
        ...prev,
        state: "error",
        errorMessage: err instanceof Error ? err.message : "Could not confirm.",
      }));
    }
  }

  async function handleCancel() {
    setSession((prev) => ({ ...prev, state: "processing" }));
    try {
      const res = await cancelVoiceAction(elderNumericId);
      await applyBackendResponse(res);
    } catch (err) {
      setSession((prev) => ({
        ...prev,
        state: "error",
        errorMessage: err instanceof Error ? err.message : "Could not cancel.",
      }));
    }
  }

  const isListening =
    session.state === "listening" ||
    session.state === "detecting_speech" ||
    session.state === "still_listening";

  return (
    <div className="flex flex-col gap-4">
      <button
        type="button"
        onClick={() => handleMicToggle(false)}
        disabled={!speechSupported || session.state === "initializing_mic"}
        className={`flex min-h-[128px] w-full flex-col items-center justify-center gap-2 rounded-3xl px-6 py-5 text-white shadow-lg transition ${
          isListening
            ? "animate-pulse bg-[var(--color-danger)]"
            : "bg-[var(--color-primary)]"
        } disabled:opacity-60`}
      >
        {isListening ? (
          <MicOff className="h-12 w-12" aria-hidden="true" />
        ) : (
          <Mic className="h-12 w-12" aria-hidden="true" />
        )}
        <span className="text-3xl font-extrabold">
          {isListening ? "Done Speaking — Tap to Send" : session.state === "initializing_mic" ? "Starting Mic..." : t.speak}
        </span>
        <span className="text-base font-medium opacity-90">
          {!speechSupported
            ? t.buttonOnlyNotice
            : isListening
              ? `Recorded ${recordedSec}s${countdownSec != null ? ` · ${countdownSec}s left` : ""}`
              : session.state === "transcribing"
                ? "Transcribing..."
                : session.state === "understanding" || session.state === "processing"
                  ? t.thinking
                  : session.state === "speaking"
                    ? "Speaking..."
                    : "Microphone inactive — tap to speak"}
        </span>
      </button>

      {voiceWarning && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--color-warn)] bg-[var(--color-warn-bg)] p-3 text-xs font-bold text-[var(--color-warn)]">
          <span>{voiceWarning}</span>
          {!allowVoiceFallback && (
            <button
              type="button"
              onClick={() => {
                setAllowVoiceFallback(true);
                setVoiceWarning(null);
              }}
              className="rounded-lg border border-current px-2 py-1 text-xs font-extrabold"
            >
              Allow fallback voice
            </button>
          )}
        </div>
      )}

      <VoiceStatus session={session} countdownSec={countdownSec} />

      <VoiceControls
        speechRate={session.speechRate}
        hasReply={Boolean(session.lastReply)}
        awaitingConfirmation={session.state === "confirmation_required"}
        onRepeat={handleRepeat}
        onToggleSlow={handleToggleSlow}
        onConfirm={handleConfirm}
        onCancel={handleCancel}
      />
    </div>
  );
}
