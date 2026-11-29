"use client";

import { Volume2, Mic, Loader2, AlertTriangle, CheckCircle2 } from "lucide-react";
import type { VoiceUiSession } from "@/lib/voice/voiceSessionManager";

export function VoiceStatus({ session }: { session: VoiceUiSession }) {
  const badgeConfig = {
    idle: { label: "Ready — Tap Microphone to Speak", tone: "bg-[var(--color-surface-muted)] text-[var(--color-text)]", Icon: Mic },
    listening: { label: "Listening... Speak Now", tone: "bg-[var(--color-primary)] text-white animate-pulse", Icon: Mic },
    processing: { label: "Understanding...", tone: "bg-[var(--color-surface-muted)] text-[var(--color-primary)]", Icon: Loader2 },
    confirmation_required: { label: "Please Confirm (Say Yes or Tap Confirm)", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]", Icon: AlertTriangle },
    speaking: { label: "Speaking...", tone: "bg-[var(--color-safe-bg)] text-[var(--color-safe)]", Icon: Volume2 },
    completed: { label: "Done", tone: "bg-[var(--color-safe-bg)] text-[var(--color-safe)]", Icon: CheckCircle2 },
    error: { label: "Could Not Hear — Use Buttons or Try Again", tone: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]", Icon: AlertTriangle },
    sos_active: { label: "Emergency Alert Active", tone: "bg-[var(--color-danger)] text-white", Icon: AlertTriangle },
  }[session.state];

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
