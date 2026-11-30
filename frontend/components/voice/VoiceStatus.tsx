"use client";

import { Volume2, Mic, Loader2, AlertTriangle, CheckCircle2, HelpCircle, XCircle } from "lucide-react";
import type { VoiceUiSession } from "@/lib/voice/voiceSessionManager";

export function getVoiceStatusBadge(state: VoiceUiSession["state"], countdownSec?: number | null) {
  return {
    idle: { label: "Ready — Tap Microphone to Speak", tone: "bg-[var(--color-surface-muted)] text-[var(--color-text)]", Icon: Mic },
    initializing_mic: { label: "Initializing Microphone...", tone: "bg-[var(--color-surface-muted)] text-[var(--color-primary)]", Icon: Loader2 },
    listening: {
      label:
        countdownSec != null && countdownSec > 0
          ? `Listening... Speak Now (${countdownSec}s)`
          : "Listening... Speak Now",
      tone: "bg-[var(--color-primary)] text-white animate-pulse",
      Icon: Mic,
    },
    detecting_speech: {
      label: "Hearing You... Keep Speaking",
      tone: "bg-[var(--color-primary)] text-white",
      Icon: Mic,
    },
    still_listening: {
      label:
        countdownSec != null && countdownSec > 0
          ? `Still Listening... (${countdownSec}s)`
          : "Still Listening...",
      tone: "bg-[var(--color-primary)] text-white",
      Icon: Mic,
    },
    transcribing: { label: "Transcribing speech...", tone: "bg-[var(--color-surface-muted)] text-[var(--color-primary)]", Icon: Loader2 },
    transcript_received: { label: "Heard You — Processing...", tone: "bg-[var(--color-surface-muted)] text-[var(--color-primary)]", Icon: Loader2 },
    understanding: { label: "Understanding...", tone: "bg-[var(--color-surface-muted)] text-[var(--color-primary)]", Icon: Loader2 },
    processing: { label: "Understanding...", tone: "bg-[var(--color-surface-muted)] text-[var(--color-primary)]", Icon: Loader2 },
    confirmation_required: { label: "Confirming — Say Yes or Tap Confirm", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]", Icon: AlertTriangle },
    executing: { label: "Executing...", tone: "bg-[var(--color-surface-muted)] text-[var(--color-primary)]", Icon: Loader2 },
    speaking: { label: "Speaking...", tone: "bg-[var(--color-safe-bg)] text-[var(--color-safe)]", Icon: Volume2 },
    completed: { label: "Completed", tone: "bg-[var(--color-safe-bg)] text-[var(--color-safe)]", Icon: CheckCircle2 },
    needs_clarification: { label: "Needs Clarification", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]", Icon: HelpCircle },
    action_failed: { label: "Could Not Complete Action — Please Try Again", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]", Icon: XCircle },
    failed: { label: "Action Failed", tone: "bg-[var(--color-danger)] text-white", Icon: XCircle },
    asr_failed: { label: "Could Not Hear — Use Buttons or Try Again", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]", Icon: AlertTriangle },
    error: { label: "Could Not Hear — Use Buttons or Try Again", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]", Icon: AlertTriangle },
    sos_active: { label: "Emergency Alert Active", tone: "bg-[var(--color-danger)] text-white", Icon: AlertTriangle },
  }[state];
}

export function VoiceStatus({
  session,
  countdownSec,
}: {
  session: VoiceUiSession;
  countdownSec?: number | null;
}) {
  const badgeConfig = getVoiceStatusBadge(session.state, countdownSec);

  const Icon = badgeConfig.Icon;

  return (
    <section
      aria-live="polite"
      className="flex flex-col gap-3 rounded-2xl border-2 border-[var(--color-border)] bg-[var(--color-surface)] p-5"
    >
      <div className={`inline-flex items-center gap-2 self-start rounded-xl px-4 py-2 text-lg font-extrabold ${badgeConfig.tone}`}>
        <Icon className="h-5 w-5" aria-hidden="true" />
        <span>{badgeConfig.label}</span>
      </div>

      {session.lastTranscript && (
        <p className="text-lg text-[var(--color-text-muted)]">
          <span className="font-bold text-[var(--color-text)]">You said: </span>
          &ldquo;{session.lastTranscript}&rdquo;
        </p>
      )}

      {session.lastReply && (
        <p className="text-2xl font-bold leading-snug text-[var(--color-text)]">
          {session.lastReply}
        </p>
      )}

      {session.errorMessage && (
        <p className="text-lg font-bold text-[var(--color-warn)]">
          {session.errorMessage}
        </p>
      )}
    </section>
  );
}
