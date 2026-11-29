"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Mic, MicOff } from "lucide-react";
import {
  cancelVoiceAction,
  confirmVoiceAction,
  sendVoiceCommand,
  type VoiceCommandResponse,
} from "@/lib/api";
import { getLocaleForLanguage } from "@/lib/voice/languageManager";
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
  onActionCompleted?: (res: VoiceCommandResponse) => void;
}

export function VoiceAssistant({
  elderNumericId,
  autoListenKey = 0,
  onActionCompleted,
}: VoiceAssistantProps) {
  const router = useRouter();
  const language = useElderStore((s) => s.language);
  const setLanguage = useElderStore((s) => s.setLanguage);
  const t = getMessages(language);

  const [session, setSession] = useState<VoiceUiSession>(initialVoiceUiSession);
  const [speechSupported, setSpeechSupported] = useState<boolean>(true);
  const [voiceWarning, setVoiceWarning] = useState<string | null>(null);
  const [allowVoiceFallback, setAllowVoiceFallback] = useState<boolean>(false);
  const handleRef = useRef<RecognitionHandle | null>(null);

  useEffect(() => {
    setSpeechSupported(isSpeechRecognitionSupported());
  }, []);

  useEffect(() => {
    let cancelled = false;
    setAllowVoiceFallback(false);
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
  }, [language]);

  useEffect(() => {
    if (autoListenKey <= 0 || !speechSupported) return;
    if (session.state === "listening" || handleRef.current) return;
    handleMicToggle();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoListenKey]);

  async function applyBackendResponse(res: VoiceCommandResponse) {
    if (res.language && res.language !== language) {
      setLanguage(res.language);
    }

    const nextState =
      res.state === "SOS_ACTIVE"
        ? "sos_active"
        : res.requires_confirmation
          ? "confirmation_required"
          : "speaking";

    setSession((prev) => ({
      ...prev,
      state: nextState,
      lastReply: res.reply_text,
      pendingAction: res.pending_action ?? null,
      speechRate: res.speech_rate,
      errorMessage: null,
    }));

    onActionCompleted?.(res);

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
    }
  }

  async function handleMicToggle() {
    if (session.state === "listening") {
      handleRef.current?.stop();
      return;
    }

    stopSpeech();
    setSession((prev) => ({
      ...prev,
      state: "listening",
      errorMessage: null,
    }));

    const rec = startSpeechRecognition(language);
    handleRef.current = rec;

    try {
      const { transcript, confidence } = await rec.promise;
      handleRef.current = null;

      setSession((prev) => ({
        ...prev,
        state: "processing",
        lastTranscript: transcript,
      }));

      const res = await sendVoiceCommand({
        transcript,
        locale: getLocaleForLanguage(language),
        confidence,
        elder_id: elderNumericId,
      });

      await applyBackendResponse(res);
    } catch (err) {
      handleRef.current = null;
      const msg = err instanceof Error ? err.message : "Voice command failed.";
      setSession((prev) => ({
        ...prev,
        state: "error",
        errorMessage: msg,
      }));
    }
  }

  async function handleRepeat() {
    if (!session.lastReply) return;
    setSession((prev) => ({ ...prev, state: "speaking" }));
    await speakText(session.lastReply, language, session.speechRate);
    setSession((prev) => ({ ...prev, state: "completed" }));
  }

  function handleToggleSlow() {
    setSession((prev) => ({
      ...prev,
      speechRate: prev.speechRate === "slow" ? "normal" : "slow",
    }));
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

  const isListening = session.state === "listening";

  return (
    <div className="flex flex-col gap-4">
      <button
        type="button"
        onClick={handleMicToggle}
        disabled={!speechSupported}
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
          {isListening ? t.listening : t.speak}
        </span>
        <span className="text-base font-medium opacity-90">
          {!speechSupported
            ? t.buttonOnlyNotice
            : isListening
              ? t.listening
              : session.state === "processing"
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

      <VoiceStatus session={session} />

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
